// Netlist probe for AgentLens: runs inside lceda-pro `invoke` on a loaded project.
// Rebuilds (refdes, pin) -> net for every schematic page via union-find on wire geometry + net names.
// Netflag/netport components provide names only; they are not counted as component pins.
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const EPS = 0.51;
const PROBE_T0 = Date.now();

const pages = (await eda.dmt_Schematic.getAllSchematicPagesInfo()) || [];
const outPages = [];

for (let pi = 0; pi < pages.length; pi++) {
  const page = pages[pi];
  await eda.dmt_EditorControl.openDocument(page.uuid);
  for (let i = 0; i < 80; i++) {
    await sleep(200);
    const cur = await eda.dmt_SelectControl.getCurrentDocumentInfo();
    if (cur && cur.uuid === page.uuid) break;
  }
  await sleep(200);

  const comps = (await eda.sch_PrimitiveComponent.getAll()) || [];
  const wires = (await eda.sch_PrimitiveWire.getAll()) || [];
  const parts = comps.filter((c) => c.componentType === 'part');
  const netflags = comps.filter((c) => c.componentType === 'netflag');
  const pinLists = await Promise.all(
    parts.map((c) => eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(c.primitiveId).catch(() => []))
  );

  const pins = [];
  parts.forEach((c, i) => {
    (pinLists[i] || []).forEach((p) => {
      pins.push({
        refdes: c.designator || c.name || c.primitiveId,
        pin: String(p.pinNumber),
        pinName: p.pinName == null ? '' : String(p.pinName),
        x: p.x,
        y: p.y,
        compNet: c.net || '',
      });
    });
  });

  const key = (x, y) => Math.round(x * 2) + '_' + Math.round(y * 2);
  const parent = new Map();
  const ensure = (k) => { if (!parent.has(k)) parent.set(k, k); return k; };
  const find = (a) => { while (parent.get(a) !== a) { parent.set(a, parent.get(parent.get(a))); a = parent.get(a); } return a; };
  const uni = (a, b) => { a = find(a); b = find(b); if (a !== b) parent.set(a, b); };
  const touch = (x1, y1, x2, y2, x, y) => {
    const dx = x2 - x1, dy = y2 - y1;
    const len2 = dx * dx + dy * dy;
    let t = len2 > 0 ? ((x - x1) * dx + (y - y1) * dy) / len2 : 0;
    t = Math.max(0, Math.min(1, t));
    const px = x1 + t * dx, py = y1 + t * dy;
    return Math.abs(px - x) <= EPS && Math.abs(py - y) <= EPS;
  };

  // 1) union each wire polyline's consecutive segments
  for (const w of wires) {
    const L = w.line || [];
    for (let i = 0; i + 3 < L.length; i += 4) {
      uni(ensure(key(L[i], L[i + 1])), ensure(key(L[i + 2], L[i + 3])));
    }
  }
  // 2) attach pins touching any wire segment
  for (const p of pins) {
    const pk = ensure(key(p.x, p.y));
    for (const w of wires) {
      const L = w.line || [];
      let done = false;
      for (let i = 0; i + 3 < L.length; i += 4) {
        if (touch(L[i], L[i + 1], L[i + 2], L[i + 3], p.x, p.y)) {
          uni(pk, ensure(key(L[i], L[i + 1])));
          done = true;
          break;
        }
      }
      if (done) break;
    }
  }
  // 3) coincident pins (net port dropped directly on a pin, etc.)
  const byKey = new Map();
  for (const p of pins) {
    const pk = ensure(key(p.x, p.y));
    if (!byKey.has(pk)) byKey.set(pk, []);
    byKey.get(pk).push(p);
  }
  for (const [k, arr] of byKey) {
    for (let i = 1; i < arr.length; i++) uni(k, ensure(key(arr[i].x, arr[i].y)));
  }
  // 4) names: netflags at coordinates + wire cached net names; same name => same net
  const groupNames = new Map();
  const addName = (k, name) => {
    if (!name) return;
    const r = find(k);
    if (!groupNames.has(r)) groupNames.set(r, new Set());
    groupNames.get(r).add(name);
  };
  for (const nf of netflags) addName(ensure(key(nf.x, nf.y)), nf.net || nf.name);
  for (const w of wires) {
    if (!w.net) continue;
    const L = w.line || [];
    if (L.length >= 4) addName(ensure(key(L[0], L[1])), w.net);
  }
  const nameToRoot = new Map();
  for (const [r, names] of [...groupNames.entries()]) {
    for (const n of names) {
      if (nameToRoot.has(n)) uni(r, nameToRoot.get(n));
      else nameToRoot.set(n, r);
    }
  }
  // 5) collect roots and names after merges
  const rootNames = new Map();
  for (const [r, names] of groupNames.entries()) {
    const rr = find(r);
    if (!rootNames.has(rr)) rootNames.set(rr, new Set());
    names.forEach((n) => rootNames.get(rr).add(n));
  }
  const groups = new Map();
  for (const p of pins) {
    const r = find(ensure(key(p.x, p.y)));
    if (!groups.has(r)) groups.set(r, []);
    groups.get(r).push(p);
  }
  const rootToNet = new Map();
  let unnamedIdx = 0;
  for (const r of groups.keys()) {
    const names = [...(rootNames.get(r) || new Set())].filter(Boolean).sort();
    if (names.length) rootToNet.set(r, names[0]);
    else rootToNet.set(r, '~unnamed~p' + pi + '_' + unnamedIdx++);
  }
  const pinsOut = pins.map((p) => ({
    refdes: String(p.refdes),
    pin: p.pin,
    pinName: p.pinName,
    net: rootToNet.get(find(ensure(key(p.x, p.y)))) || '~unnamed~p' + pi,
  }));
  const netSet = new Set(pinsOut.map((p) => p.net));
  outPages.push({
    uuid: page.uuid,
    name: page.name || null,
    pins: pinsOut,
    stats: {
      parts: parts.length,
      netflags: netflags.length,
      pins: pinsOut.length,
      nets: netSet.size,
      wires: wires.length,
      unnamedNets: [...netSet].filter((n) => n.startsWith('~unnamed~')).length,
    },
  });
}

return { elapsedMs: Date.now() - PROBE_T0, pageCount: outPages.length, pages: outPages };
