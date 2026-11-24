import { describe, expect, it } from 'vitest';
import { toCsv } from './csv';

describe('toCsv', () => {
  it('writes a header and rows with CRLF', () => {
    expect(toCsv(['a', 'b'], [[1, 'x'], [2, 'y']])).toBe('a,b\r\n1,x\r\n2,y');
  });
  it('quotes commas, quotes and newlines; blanks null', () => {
    expect(toCsv(['a'], [['x,y'], ['say "hi"'], ['l1\nl2'], [null]])).toBe('a\r\n"x,y"\r\n"say ""hi"""\r\n"l1\nl2"\r\n');
  });
});
