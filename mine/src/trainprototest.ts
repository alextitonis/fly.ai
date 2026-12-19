import test from "node:test";
import assert from "node:assert/strict";
import { runSpec, replaySettingFor, RunSpecError, type ReplayFitness } from "./train.ts";

test("runSpec rejects prototype-polluting replay key paths", () => {
  for (const badPath of ["__proto__.flyaiPolluted", "constructor.prototype.flyaiPolluted", "nested.__proto__.x", "prototype.x"]) {
    assert.throws(
      () => runSpec({
        kind: "evolve",
        dim: 1,
        fitness: {
          builtin: "replay",
          data: "a".repeat(64),
          setting: { rule: { strategy: "momentum" } },
          keys: [{ path: badPath, lo: 1, hi: 10 }],
        },
      }),
      RunSpecError,
      `expected ${badPath} to be rejected`,
    );
  }
});

test("replaySettingFor refuses forbidden path segments and handles primitive intermediates", () => {
  const f: ReplayFitness = {
    builtin: "replay",
    data: "a".repeat(64),
    block: 96,
    setting: { fee: 0.003, usd: 2500, every: 64, rule: { strategy: "momentum", band: 5 } },
    keys: [{ path: "__proto__.flyaiPolluted", lo: 1, hi: 10 }],
  };
  try {
    assert.throws(() => replaySettingFor(f, new Float64Array([0])), RunSpecError);
    assert.equal(({} as Record<string, unknown>).flyaiPolluted, undefined);
  } finally {
    delete (Object.prototype as Record<string, unknown>).flyaiPolluted;
  }

  const safe: ReplayFitness = { ...f, keys: [{ path: "band.lo", lo: 1, hi: 10 }] };
  const out = replaySettingFor(safe, new Float64Array([0]));
  assert.deepEqual(out.rule.band, { lo: 5.5 });
});
