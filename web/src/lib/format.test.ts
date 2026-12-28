import assert from "node:assert/strict";
import { test } from "node:test";
import { fmtNum, fmtUnit } from "./format.ts";

test("valor que arredonda a zero sai sem sinal; os demais mantêm o sinal", () => {
  assert.equal(fmtNum(-0.004, 2), "0,00");
  assert.equal(fmtNum(-0.3, 0), "0");
  assert.equal(fmtUnit(-0.04, 1, "%"), "0,0%");
  assert.equal(fmtNum(-0.006, 2), "-0,01");
  assert.equal(fmtNum(-1000, 0), "-1.000");
  assert.equal(fmtNum(null, 1), "n/d");
});
