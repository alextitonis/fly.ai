/**
 * Flyverse stake payout signing (src/stakes-sign.ts): a claim that cannot abi.encode into the
 * contract's six words is refused, not signed into a signature claim() can never verify.
 *   npm run test:stakessign
 */
import { makeStakeSigner } from "./stakes-sign.ts";

let failed = 0;
const check = (name: string, ok: boolean, detail = "") => {
  console.log(`${ok ? "ok  " : "FAIL"} ${name}${detail ? `  (${detail})` : ""}`);
  if (!ok) failed++;
};
const throws = (fn: () => unknown) => { try { fn(); return false; } catch { return true; } };

const KEY = `0x${"00".repeat(31)}01`;
const CONTRACT = "0x00000000000000000000000000000000000000aa";
const TO = "0x00000000000000000000000000000000000000bb";
const signer = makeStakeSigner(KEY, CONTRACT);

check("a well-formed claim signs 65 bytes", /^0x[0-9a-f]{130}$/.test(signer.sign("2a", TO, 1000n, false)));
check("signing is deterministic", signer.sign("2a", TO, 1000n, false) === signer.sign("2a", TO, 1000n, false));
check("zero and max uint256 units sign", !!signer.sign("2a", TO, 0n, true) && !!signer.sign("2a", TO, 2n ** 256n - 1n, false));
check("negative units refused", throws(() => signer.sign("2a", TO, -1n, false)));
check("units past uint256 refused", throws(() => signer.sign("2a", TO, 2n ** 256n, false)));
check("a short payout address refused", throws(() => signer.sign("2a", "0x1234", 1n, false)));
check("a non-hex id refused", throws(() => signer.sign("zz", TO, 1n, false)));
check("an id wider than one word refused", throws(() => signer.sign("ab".repeat(33), TO, 1n, false)));
check("a non-hex key refused, not read as zero bytes", throws(() => makeStakeSigner("zz".repeat(32), CONTRACT)));
check("a key with a trailing nibble refused", throws(() => makeStakeSigner(`${"ab".repeat(32)}c`, CONTRACT)));
check("a short contract address refused", throws(() => makeStakeSigner(KEY, "0x1234")));
check("a fractional chainId refused", throws(() => makeStakeSigner(KEY, CONTRACT, 4663.5)));

if (failed) {
  console.log(`${failed} check(s) failed`);
  process.exit(1);
}
console.log("stakes-sign ok");
