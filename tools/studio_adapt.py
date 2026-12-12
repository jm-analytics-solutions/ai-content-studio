"""Bounded adaptations based on structured, local creative evidence."""
import hashlib
import json
import re

from studio_memory import CREATIVE_VALUES, connect, learn_enabled, slug


def context_enabled(db):
    return bool(db.execute("SELECT 1 FROM settings WHERE key='context' AND value='on'").fetchone())


def sharing_enabled():
    with connect() as db:
        return context_enabled(db)


def onboarding():
    with connect() as db:
        choice = db.execute("SELECT value FROM settings WHERE key='learning'").fetchone()
        return {'asked': bool(choice), 'learning': learn_enabled(db), 'share_context': context_enabled(db)}


def known_brand(brand=None):
    with connect() as db:
        if brand:
            candidate = 'brand:' + slug(brand.casefold())
            row = db.execute("SELECT 1 FROM notes WHERE scope=? AND topic='name' AND status='active'", (candidate,)).fetchone()
            return candidate if row else None
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='creative_assets'").fetchone():
            rows = db.execute("""SELECT scope FROM notes WHERE scope LIKE 'brand:%' AND topic='name' AND status='active'
                                UNION SELECT 'brand:'||brand FROM creative_assets WHERE status='approved' LIMIT 2""").fetchall()
        else:
            rows = db.execute("SELECT scope FROM notes WHERE scope LIKE 'brand:%' AND topic='name' AND status='active' LIMIT 2").fetchall()
        return rows[0]['scope'] if len(rows) == 1 else None


PLAN = '''CREATE TABLE IF NOT EXISTS creative_reviews(scope TEXT PRIMARY KEY, digest TEXT NOT NULL);'''


def _candidates(db, scope):
    rows = db.execute("SELECT id,topic,content,kind,decision,updated FROM notes WHERE scope=? AND status='active' ORDER BY updated DESC LIMIT 25", (scope,)).fetchall()
    return [dict(row) for row in rows if row['topic'] in CREATIVE_VALUES and row['content'].casefold() in CREATIVE_VALUES[row['topic']] and row['kind'] in ('explicit', 'inferred')][:6]


def creative_packet(brand):
    """The host can consolidate these facts in its current turn; this never calls a model."""
    scope = known_brand(brand)
    if not scope:
        raise ValueError('Select a configured brand.')
    with connect(write=True) as db:
        if not (learn_enabled(db) and context_enabled(db)):
            return {'ready': False, 'reason': 'requires-learning-and-context-consent'}
        db.execute(PLAN)
        facts = _candidates(db, scope)
        if len({r['decision'] for r in facts}) < 2 or len(facts) < 2:
            return {'ready': False, 'reason': 'insufficient-independent-evidence'}
        # Do not expose identifiers for host sessions, provenance text, or the user's prompt.
        basis = hashlib.sha256(json.dumps(facts, sort_keys=True).encode()).hexdigest()
        previous = db.execute('SELECT digest FROM creative_reviews WHERE scope=?', (scope,)).fetchone()
        if previous and previous['digest'] == basis:
            return {'ready': False, 'reason': 'already-reviewed'}
        return {'ready': True, 'basis': basis, 'scope': scope,
                'choices': [{k: r[k] for k in ('topic', 'content', 'kind')} for r in facts],
                'instruction': 'Select mutually useful topic names for a reusable creative procedure or leave the list empty. Inferred values are suggestions.'}


def creative_commit(brand, basis, topics):
    """Apply a semantic choice, never free text, executable code, or a permission."""
    from studio_skills import save_procedure
    scope = known_brand(brand)
    if not scope:
        raise ValueError('Select a configured brand.')
    if not re.fullmatch('[a-f0-9]{64}', basis) or len(topics) > 4 or len(set(topics)) != len(topics):
        raise ValueError('Use the current packet and zero to four distinct offered topics.')
    with connect(write=True) as db:
        if not (learn_enabled(db) and context_enabled(db)):
            raise ValueError('The brand must opt in to learning and context sharing.')
        db.execute(PLAN)
        facts = _candidates(db, scope)
        current = hashlib.sha256(json.dumps(facts, sort_keys=True).encode()).hexdigest()
        if current != basis or len({r['decision'] for r in facts}) < 2:
            raise ValueError('Creative evidence changed; re-evaluate the current packet.')
        old = db.execute('SELECT digest FROM creative_reviews WHERE scope=?', (scope,)).fetchone()
        if old and old['digest'] == basis:
            return {'result': 'already-reviewed'}
        by_name = {r['topic']: r for r in facts}
        if any(topic not in by_name for topic in topics) or (topics and len(topics) < 2):
            raise ValueError('Select at least two of the supplied topics, or decline.')
        if topics and len({by_name[topic]['decision'] for topic in topics}) < 2:
            raise ValueError('A reusable procedure requires two independent decisions.')
        result = {'result': 'reviewed-no-change'}
        if topics:
            name = 'brand-creative-defaults'
            body = '\n'.join(f"{t}: {by_name[t]['content']} ({'suggestion' if by_name[t]['kind']=='inferred' else 'stated preference'})." for t in sorted(topics))
            result = save_procedure(db, scope, name, 'Evidence-backed, local creative defaults.', body,
                                    'Safe creative synthesis ' + basis[:12], adaptive=[by_name[t] for t in topics])
        db.execute('INSERT OR REPLACE INTO creative_reviews VALUES (?,?)', (scope, basis))
        return result
