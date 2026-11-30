// Compile all contracts with solc-js; emit build/artifacts.json {ContractName: {abi, bin}}
const solc = require('solc');
const fs = require('fs');
const path = require('path');

const dir = path.join(__dirname, 'contracts');
const sources = {};
for (const f of fs.readdirSync(dir)) if (f.endsWith('.sol')) sources[f] = { content: fs.readFileSync(path.join(dir, f), 'utf8') };

const input = {
  language: 'Solidity',
  sources,
  settings: {
    optimizer: { enabled: true, runs: 200 },
    outputSelection: { '*': { '*': ['abi', 'evm.bytecode.object', 'evm.gasEstimates'] } },
  },
};
function findImports(p) { const fp = path.join(dir, p); return fs.existsSync(fp) ? { contents: fs.readFileSync(fp, 'utf8') } : { error: 'not found' }; }
const out = JSON.parse(solc.compile(JSON.stringify(input), { import: findImports }));
let fatal = false;
for (const e of out.errors || []) { console.error(e.formattedMessage); if (e.severity === 'error') fatal = true; }
if (fatal) process.exit(1);
const artifacts = {};
for (const file of Object.keys(out.contracts)) for (const name of Object.keys(out.contracts[file])) {
  const c = out.contracts[file][name];
  if (c.evm.bytecode.object) artifacts[name] = { abi: c.abi, bin: c.evm.bytecode.object };
}
fs.mkdirSync(path.join(__dirname, 'build'), { recursive: true });
fs.writeFileSync(path.join(__dirname, 'build', 'artifacts.json'), JSON.stringify(artifacts));
console.log('compiled:', Object.keys(artifacts).join(', '));
