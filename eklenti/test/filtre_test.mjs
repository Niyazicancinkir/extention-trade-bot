// node eklenti/test/filtre_test.mjs  -> JS göstergeleri Python (filtre.py) ile aynı sonucu veriyor mu?
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
import * as f from "../filtre.js";

const b = JSON.parse(readFileSync(new URL("./python_beklenen.json", import.meta.url), "utf-8"));
const kapanis = b.mumlar.map((m) => m[4]);
const yakin = (a, e, ad) => assert.ok(Math.abs(a - e) <= 1e-9 * Math.max(1, Math.abs(e)), `${ad}: ${a} != ${e}`);

f.rsi(kapanis).slice(-5).forEach((v, i) => yakin(v, b.rsi_son5[i], `RSI[${i}]`));
f.macd(kapanis).hist.slice(-5).forEach((v, i) => yakin(v, b.hist_son5[i], `MACD hist[${i}]`));
for (const yon of ["LONG", "SHORT"]) {
  const js = f.mumlardanKarar(yon, b.mumlar), py = b[`karar_${yon.toLowerCase()}`];
  assert.equal(js.onay, py.onay, `${yon} karar`);
  yakin(js.rsi, py.rsi, `${yon} rsi`);
}
const s = f.korumaSeviyeleri("SHORT", 100, 95, 92);
assert.deepEqual([s.tp, s.sl, s.kaynak], b.seviye);
assert.equal(f.filtreSatiri(f.kararVer("SHORT", 78.4, 0.12), new Date("2026-12-15T11:32:00Z")), b.red_satiri);
assert.equal(f.coinAdi("1000PEPEUSDT"), "PEPE");
assert.equal(f.sayi(-8.418e-6), "-0.0000084");
assert.equal(f.girisCokUzakMi(0.027, 0.0164).uzak, true);
assert.deepEqual(f.kapanmisMumlar([[0], [3_600_000]], 5_000_000, "1h"), [[0]]);
console.log("filtre.js = filtre.py: tüm kontroller geçti");
