import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { existsSync } from 'node:fs';
const file = (p) => fileURLToPath(new URL(p, import.meta.url));
const system = process.platform === 'win32' ? 'python.exe' : 'python3';
const local = file(process.platform === 'win32' ? '../tools/.venv/Scripts/python.exe' : '../tools/.venv/bin/python');
for (const exe of [...(existsSync(local) ? [local] : []), system]) {
  const test = spawnSync(exe, ['-c', 'import importlib.metadata as m; assert m.version("mcp")=="1.28.1"'], {stdio:'ignore',timeout:3000});
  if (test.status !== 0) continue;
  const result = spawnSync(exe, [file('../tools/acs_mcp.py')], {stdio:'inherit'});
  process.exit(result.status ?? 1);
}
console.error('AI Content Studio MCP requires the optional SDK pinned in requirements-mcp.txt. See INSTALL.md.');
process.exit(2);
