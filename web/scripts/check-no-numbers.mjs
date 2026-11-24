#!/usr/bin/env node
/**
 * No typed-in numbers (spec section 1): every figure on screen comes from a data file.
 *
 * Rule. Under web/src/ a file fails when it contains
 *   1. a numeric literal in code (12, 3.5, 1_000, 0xFF, 1e6) that is not 0, 1, -1 or 2, or
 *   2. a standalone figure inside a string, template text or JSX text: a token made only of digits,
 *      separators, a sign and an optional % or unit-free suffix (for example "58,219", "2026-11", "3.2%").
 * Allowed without a marker:
 *   - 0, 1, -1 and 2 as code literals;
 *   - a number used as an array index, a[3] (a literal directly inside [] after an identifier, ] or ));
 *   - digits inside class-name style tokens, because such a token also holds letters or symbols
 *     ("size-4", "w-[208px]", "grid-cols-12", "#2E5E8C", "P50"), and in comments, import paths and CSS files.
 * Exempt files: src/config.ts (layout constants and thresholds), src/lib/chartTheme.ts (colours and
 * chart sizes), every *.css file, and *.test.ts files (tests assert on fixed values).
 * Escape hatch: put `// check-numbers: allow <reason>` on the line above a line, or at the end of it,
 * for wording that is fixed by the spec (the P10/P50/P90 sentence in the glossary).
 *
 * Usage: node scripts/check-no-numbers.mjs [dir]   (default: src)   Exit code 1 on any finding.
 */
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = resolve(fileURLToPath(new URL('..', import.meta.url)));
const target = resolve(root, process.argv[2] ?? 'src');

const ALLOWED_VALUES = new Set(['0', '1', '2']);
const EXEMPT_FILES = new Set(['src/config.ts', 'src/lib/chartTheme.ts']);
const CODE_EXT = /\.(ts|tsx|js|jsx|mjs)$/;
const ALLOW_MARK = /check-numbers:\s*allow/;
// A figure on its own: optional sign/currency, digits with , . - / separators, optional %.
const FIGURE = /^[+\-−$]?\d[\d,._:/-]*%?$/;

function walk(dir) {
  const out = [];
  for (const name of readdirSync(dir)) {
    const full = join(dir, name);
    if (statSync(full).isDirectory()) out.push(...walk(full));
    else out.push(full);
  }
  return out;
}

function isExempt(file) {
  const rel = relative(root, file).split(sep).join('/');
  return EXEMPT_FILES.has(rel) || /\.css$/.test(rel) || /\.test\.(ts|tsx)$/.test(rel) || !CODE_EXT.test(rel);
}

/** Split a source file into code, string text and JSX text spans, with line numbers. */
function scan(source) {
  const findings = [];
  const lines = source.split('\n');
  const line = (i) => source.slice(0, i).split('\n').length;
  let i = 0;
  let prevSig = ''; // previous significant character in code
  const templateStack = []; // brace depth markers for ${ } inside templates
  let braceDepth = 0;

  const flagFigures = (text, at) => {
    for (const token of text.split(/\s+/)) {
      const t = token.replace(/^[("'`]+|[)"'`.,;:!?]+$/g, (m) => (/%/.test(m) ? m : ''));
      if (FIGURE.test(t) && !(ALLOWED_VALUES.has(t))) findings.push({ line: line(at), text: token, kind: 'figure in text' });
    }
  };

  const readString = (quote) => {
    const start = i;
    i++;
    let text = '';
    while (i < source.length && source[i] !== quote && source[i] !== '\n') {
      if (source[i] === '\\') { text += source[i + 1] ?? ''; i += 2; continue; }
      text += source[i++];
    }
    i++;
    // import/export paths are not data
    const before = source.slice(Math.max(0, start - 40), start);
    if (!/(from\s*|import\s*\(?\s*|require\(\s*)$/.test(before)) flagFigures(text, start);
  };

  const readTemplate = () => {
    // template text up to ${ or closing backtick
    i++;
    let text = '';
    const start = i;
    while (i < source.length) {
      if (source[i] === '\\') { i += 2; continue; }
      if (source[i] === '`') { flagFigures(text, start); i++; return; }
      if (source[i] === '$' && source[i + 1] === '{') {
        flagFigures(text, start);
        i += 2;
        templateStack.push(braceDepth);
        braceDepth++;
        return 'expr';
      }
      text += source[i++];
    }
  };

  while (i < source.length) {
    const c = source[i];
    const n = source[i + 1];
    if (c === '/' && n === '/') { while (i < source.length && source[i] !== '\n') i++; continue; }
    if (c === '/' && n === '*') { i = source.indexOf('*/', i + 2); i = i < 0 ? source.length : i + 2; continue; }
    if (c === '/' && (prevSig === '' || /[(,=:[!&|?{};+*<>~^%-]/.test(prevSig))) {
      // regex literal: skip to the closing slash, honouring character classes and escapes
      i++;
      let inClass = false;
      while (i < source.length && source[i] !== '\n') {
        if (source[i] === '\\') { i += 2; continue; }
        if (source[i] === '[') inClass = true;
        else if (source[i] === ']') inClass = false;
        else if (source[i] === '/' && !inClass) break;
        i++;
      }
      i++;
      while (/[a-z]/.test(source[i] ?? '')) i++;
      prevSig = '0';
      continue;
    }
    if (c === '"' || c === "'") { readString(c); prevSig = '"'; continue; }
    if (c === '`') { readTemplate(); prevSig = '`'; continue; }
    if (c === '{') { braceDepth++; prevSig = c; i++; continue; }
    if (c === '}') {
      braceDepth--;
      i++;
      if (templateStack.length && templateStack[templateStack.length - 1] === braceDepth) {
        templateStack.pop();
        // resume template text
        const start = i;
        let text = '';
        while (i < source.length) {
          if (source[i] === '\\') { i += 2; continue; }
          if (source[i] === '`') { flagFigures(text, start); i++; break; }
          if (source[i] === '$' && source[i + 1] === '{') {
            flagFigures(text, start);
            i += 2;
            templateStack.push(braceDepth);
            braceDepth++;
            break;
          }
          text += source[i++];
        }
      }
      prevSig = '}';
      continue;
    }
    // JSX text: between > and < on the same line, outside braces, not an arrow or comparison
    if (c === '>' && prevSig !== '=' && prevSig !== '-') {
      const end = source.indexOf('<', i);
      const brace = source.indexOf('{', i);
      const nl = source.indexOf('\n', i + 1);
      const limit = [end, brace].filter((x) => x >= 0);
      if (end > i && (brace < 0 || end < brace) && /[A-Za-z]/.test(source.slice(i + 1, end)) ) {
        void limit; void nl;
        flagFigures(source.slice(i + 1, end), i + 1);
      }
      prevSig = c; i++; continue;
    }
    // numeric literal in code
    if (/[0-9]/.test(c) || (c === '.' && /[0-9]/.test(n ?? ''))) {
      if (/[A-Za-z_$]/.test(source[i - 1] ?? '')) { // part of an identifier such as t1
        while (/[\w$]/.test(source[i] ?? '')) i++;
        continue;
      }
      const m = /^(0[xX][0-9a-fA-F_]+|0[bB][01_]+|\d[\d_]*\.?\d*(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?)n?/.exec(source.slice(i));
      const raw = m ? m[0] : c;
      const start = i;
      i += raw.length;
      const value = raw.replace(/_/g, '');
      const negative = prevSig === '-' && /[(,=:?\[]|return/.test(source.slice(Math.max(0, start - 6), start - 1).trim().slice(-1) || '(');
      const isIndex = prevSig === '[' && source[i] === ']' && /[\w\])]/.test((source.slice(0, start - 1).trimEnd().slice(-1)) || '');
      const allowed = ALLOWED_VALUES.has(value) || (negative && value === '1') || isIndex;
      if (!allowed) findings.push({ line: line(start), text: raw, kind: 'numeric literal' });
      prevSig = '0';
      continue;
    }
    if (!/\s/.test(c)) prevSig = c;
    i++;
  }
  return findings.filter((f) => {
    const here = lines[f.line - 1] ?? '';
    const above = lines[f.line - 2] ?? '';
    return !(ALLOW_MARK.test(here) || ALLOW_MARK.test(above));
  });
}

const failures = [];
for (const file of walk(target)) {
  if (isExempt(file)) continue;
  for (const f of scan(readFileSync(file, 'utf8'))) failures.push({ file: relative(root, file), ...f });
}

if (failures.length) {
  console.error('check:numbers failed. Numbers on screen must come from data files, or live in src/config.ts.\n');
  for (const f of failures) console.error(`  ${f.file}:${f.line}  ${f.kind}: ${f.text}`);
  console.error(`\n${failures.length} finding(s). Rule: see the header of scripts/check-no-numbers.mjs.`);
  process.exit(1);
}
console.log('check:numbers ok: no typed-in numbers under src/ (config.ts, chartTheme.ts, CSS and tests exempt).');
