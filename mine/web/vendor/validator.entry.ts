/**
 * The source of web/vendor/validator.js: everything a validating miner runs in the browser, in one file with no bare
 * imports (the mining site and the extension load scripts unbundled). Rebuild after changing src/bundlecheck.ts:
 *   ../flytrade/web/node_modules/.bin/esbuild web/vendor/validator.entry.ts --bundle --format=esm --minify --target=es2022 --outfile=web/vendor/validator.js
 * (run in mine/; mine has no bundler of its own)
 */
export { anchorDigest, checkBundle, CHECKER_VERSION, dayRoot, FLY_CHAIN_RPCS, rpcLookup } from "../../src/bundlecheck.ts";
export { secp256k1 } from "@noble/curves/secp256k1.js";
export { keccak_256 } from "@noble/hashes/sha3.js";
// the post-quantum signature check on its own, for "Check a log yourself" on /quantum (docs/assets/logcheck.js, 2026-12-06)
export { ml_dsa65 } from "@noble/post-quantum/ml-dsa.js";
export { canonicalMessage, merkleRoot, messageLeaf } from "../../src/bundlecheck.ts";
