import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { existsSync } from 'node:fs';

const path = (p) => fileURLToPath(new URL(p, import.meta.url));
export function hook(host, payload) {
  const local = path(process.platform === 'win32' ? '../tools/.venv/Scripts/python.exe' : '../tools/.venv/bin/python');
  const choices = existsSync(local) ? [local] : (process.platform === 'win32' ? ['python.exe'] : ['python3']);
  for (const exe of choices) {
    const result = spawnSync(exe, [path('./event.py'), host], { input: payload, encoding:'utf8', timeout:1800, maxBuffer:8192, windowsHide:true });
    if (!result.error && result.status === 0) return result.stdout.trim();
  }
  return '';
}

if (process.argv[2] === 'codex' || process.argv[2] === 'claude') {
  const chunks = [];
  let size = 0;
  for await (const chunk of process.stdin) {
    size += chunk.length;
    if (size > 65536) break;
    chunks.push(chunk);
  }
  if (size <= 65536) {
    const value = hook(process.argv[2], Buffer.concat(chunks).toString('utf8'));
    if (value) process.stdout.write(value + '\n');
  }
}
