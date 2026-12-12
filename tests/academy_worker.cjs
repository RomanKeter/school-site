/* node tests/academy_worker.cjs — exercise the actual service worker handlers. */
const assert = require("node:assert/strict");
const callbacks = {};
global.self = {
  location: { origin: "https://school.invalid" },
  addEventListener(name, callback) { callbacks[name] = callback; }
};
let online = true;
const added = [];
global.fetch = async (_, options) => {
  assert.equal(options.cache, "no-store");
  if (!online) throw Error("offline");
  return "fresh";
};
global.caches = {
  match() { throw Error("Private request reached caches.match"); },
  open: async () => ({ add: async (u) => added.push(u) }),
};
require("../static/js/sw.js");
async function run() {
  for (const path of ["/api/academy/position/1/", "/academy/", "/api/academy/parent/2/",
                       "/api/%61cademy/position/1/?from=search"]) {
    for (const connected of [true, false]) {
      online = connected;
      let response;
      callbacks.fetch({
        request: new Request(self.location.origin + path),
        respondWith(r) { response = r; },
      });
      if (online) assert.equal(await response, "fresh");
      else await assert.rejects(response, /offline/);
    }
  }
  let pending;
  callbacks.message({
    data: {type:"cache-urls", urls:["/api/academy/parent/1/", "/academy/", "/static/example.css"]},
    waitUntil(task) { pending = task; },
  });
  await pending;
  assert.deepEqual(added, ["/static/example.css"]);
  console.log("OK: private routes never read from cache or enter prefetch");
}
run().catch((e) => { console.error(e); process.exitCode = 1; });
