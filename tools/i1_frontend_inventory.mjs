/** Conservative static inventory, not proof of execution or permission to delete code.
 * Run: node tools/i1_frontend_inventory.mjs [output.json]
 */
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const requireFrontend = createRequire(path.join(root, 'frontend/package.json'));
const ts = requireFrontend('typescript');
const relative = file => path.relative(root, file).split(path.sep).join('/');
const sourceRoot = path.join(root, 'frontend/src');
function walk(directory) {
  return fs.readdirSync(directory, { withFileTypes: true }).flatMap(item => {
    const file = path.join(directory, item.name);
    return item.isDirectory() ? walk(file) : [file];
  });
}
const files = walk(sourceRoot).filter(file => /\.(tsx?|css)$/.test(file));
const fileSet = new Set(files);
function resolve(from, specifier) {
  if (!specifier.startsWith('.')) return null;
  const base = path.resolve(path.dirname(from), specifier);
  return [base, ...['.ts', '.tsx', '.css', '/index.ts', '/index.tsx'].map(ext => base + ext)]
    .find(candidate => fileSet.has(candidate)) ?? null;
}
const edges = [], unresolved = [], trees = new Map();
for (const file of files) {
  const text = fs.readFileSync(file, 'utf8');
  const imports = [];
  if (file.endsWith('.css')) {
    for (const match of text.matchAll(/@import\s+(?:url\()?['"]([^'"]+)['"]/g)) imports.push([match[1], 'css']);
  } else {
    const tree = ts.createSourceFile(file, text, ts.ScriptTarget.Latest, true);
    trees.set(file, tree);
    function visit(node) {
      if ((ts.isImportDeclaration(node) || ts.isExportDeclaration(node)) && node.moduleSpecifier && ts.isStringLiteral(node.moduleSpecifier)) {
        imports.push([node.moduleSpecifier.text, node.importClause?.isTypeOnly || node.isTypeOnly ? 'type' : 'static']);
      } else if (ts.isCallExpression(node) && node.expression.kind === ts.SyntaxKind.ImportKeyword && node.arguments.length === 1 && ts.isStringLiteral(node.arguments[0])) {
        imports.push([node.arguments[0].text, 'dynamic']);
      }
      ts.forEachChild(node, visit);
    }
    visit(tree);
  }
  for (const [specifier, kind] of imports) {
    const target = resolve(file, specifier);
    if (target) edges.push({ from: relative(file), to: relative(target), kind });
    else if (specifier.startsWith('.')) unresolved.push({ from: relative(file), specifier, kind });
  }
}
const entry = 'frontend/src/main.tsx', reachable = new Set();
function follow(file) {
  if (reachable.has(file)) return;
  reachable.add(file);
  for (const edge of edges.filter(edge => edge.from === file)) follow(edge.to);
}
follow(entry);
const notReachable = files.map(relative).filter(file => !reachable.has(file));
const testFiles = walk(path.join(root, 'frontend/tests')).map(relative);
const packageJson = JSON.parse(fs.readFileSync(path.join(root, 'frontend/package.json'), 'utf8'));
const npmTest = packageJson.scripts.test;
const unitTestsOutsideNpm = testFiles.filter(file => file.endsWith('.test.ts') && !npmTest.includes(file.slice('frontend/'.length)));
const apiFile = path.join(root, 'frontend/src/api.ts');
const methods = [];
function methodsIn(node) {
  if (ts.isMethodDeclaration(node) && node.name && ts.isIdentifier(node.name)) methods.push(node.name.text);
  ts.forEachChild(node, methodsIn);
}
const factory = trees.get(apiFile).statements.find(node => ts.isFunctionDeclaration(node) && node.name?.text === 'createApiClient');
if (!factory?.body) throw Error('createApiClient entry missing');
methodsIn(factory.body);
const methodReferences = [...new Set(methods)].map(name => ({
  name,
  consumers: files.filter(file => relative(file) !== 'frontend/src/api.ts' && reachable.has(relative(file)) &&
    new RegExp('\\.\\s*' + name + '\\s*\\(').test(fs.readFileSync(file, 'utf8'))).map(relative),
}));
const report = {
  audited_base_commit: execFileSync('git', ['rev-parse', 'HEAD'], { cwd: root, encoding: 'utf8' }).trim(),
  source_tree_sha256: createHash('sha256').update([...files, path.join(root, 'frontend/package.json')].sort()
    .map(file => relative(file) + '\0' + fs.readFileSync(file, 'utf8').replace(/\r\n/g, '\n')).join('\0')).digest('hex'),
  provenance: 'Base commit plus the LF-normalized source content fingerprint; uncommitted changes, if any, are included in that fingerprint.',
  method: 'TypeScript AST relative static/dynamic imports and CSS imports; type-only edges retained conservatively. API member text references are candidates, not a call graph.',
  limits: ['No browser execution proof', 'No automatic deletion', 'Package imports and runtime string imports are not resolved', 'Unreachable preview/test/demo/internal modules may be intentional', 'API aliases and indirect dispatch need manual review'],
  entry, source_files: files.length, reachable_files: reachable.size,
  imports: edges, unresolved_relative_imports: unresolved,
  not_reachable_from_product_entry: notReachable,
  product_preview_edges: edges.filter(edge => reachable.has(edge.from) && edge.to.includes('/previews/')),
  unit_tests_outside_npm_test: unitTestsOutsideNpm,
  separately_invoked_integration_tests: testFiles.filter(file => file.endsWith('.integration.ts')),
  api_method_references: methodReferences,
};
const output = process.argv[2];
if (output) {
  fs.mkdirSync(path.dirname(path.resolve(output)), { recursive: true });
  fs.writeFileSync(output, JSON.stringify(report, null, 2) + '\n');
}
console.log(JSON.stringify({
  audited_base_commit: report.audited_base_commit, source_tree_sha256: report.source_tree_sha256, source_files: files.length, reachable_files: reachable.size,
  unreachable_candidates: notReachable, unresolved_relative_imports: unresolved,
  unit_tests_outside_npm_test: unitTestsOutsideNpm,
  api_methods_without_direct_product_reference: methodReferences.filter(item => !item.consumers.length).map(item => item.name),
  product_preview_edges: report.product_preview_edges,
}, null, 2));
