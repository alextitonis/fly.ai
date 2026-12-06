import assert from "node:assert/strict";
import { test } from "node:test";
import { coachMe, inbox, prefs, setPrefs, signedIn, SignedOut } from "./store.ts";

const storage = new Map<string, string>();
Object.defineProperty(globalThis, "localStorage", {
  configurable: true,
  value: {
    getItem: (key: string) => storage.get(key) ?? null,
    setItem: (key: string, value: string) => storage.set(key, value),
  },
});

for (const [name, request] of [["mine", inbox], ["coach", coachMe]] as const) {
  test(`${name}: a delayed 401 preserves a newer sign-in`, async (t) => {
    const petTokenUntil = Date.now() + 7 * 86_400_000;
    setPrefs({ wallet: "0x" + "1".repeat(40), petToken: "old", petTokenUntil });
    let respond!: (response: Response) => void;
    const response = new Promise<Response>((resolve) => { respond = resolve; });
    t.mock.method(globalThis, "fetch", (_url: string, init: RequestInit) => {
      assert.equal(new Headers(init.headers).get("x-flyai-pet"), "old");
      return response;
    });

    const pending = request();
    setPrefs({ petToken: "new", petTokenUntil });
    respond(new Response("{}", { status: 401 }));
    await assert.rejects(pending, SignedOut);
    assert.equal(prefs().petToken, "new");
    assert.equal(prefs().petTokenUntil, petTokenUntil);
    assert.equal(signedIn(), true);
  });

  test(`${name}: a 401 still clears the token it rejected`, async (t) => {
    setPrefs({ petToken: "current", petTokenUntil: Date.now() + 7 * 86_400_000 });
    t.mock.method(globalThis, "fetch", async () => new Response("{}", { status: 401 }));

    await assert.rejects(request(), SignedOut);
    assert.equal(prefs().petToken, null);
    assert.equal(prefs().petTokenUntil, 0);
  });
}
