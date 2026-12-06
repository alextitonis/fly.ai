# Expedition proposal: Desk Lamp (issue #55)

One new place plus five items that drop there, including a 3-piece
**Light set** and one legendary. All ids, slots and rarities use the
existing enums (`ExpItem` / `ExpPlace` in `flypet/src/store.ts`); the
art is 32x32 PNGs in `flypet/public/items/`, named by item id, drawn
on a 16x16 grid and scaled 2x, in the style of the existing sprites
(dark `#1b1b1b` outline, flat fills, transparent background, no
semi-transparent pixels).

The team wires this in on the server (`mine/src/expeditionsdata.ts`);
nothing here changes any code or behaviour — this PR only adds the
proposal file and the five new art files. A ready-to-paste wire-in
block is at the end of this file.

It does not overlap the merged Flower Pot proposal (#75), the merged
Bin set proposal (#76), the merged Teacup proposal (#137), the open
Honey Jar proposal (#81), or the parallel Bookshelf proposal —
different place, different items, different ids.

## New place: Desk Lamp

| field | value |
|---|---|
| id | `desk-lamp` |
| level | 30 (the next step after the parallel Bookshelf proposal at level 26) |
| trip lengths | `[1440, 2880]` minutes (24 h / 48 h) |
| risk | 0.30 — the chance of being swatted, before Guard (fruit 0, bin 0.08, picnic 0.12, compost 0.15, flower-pot 0.18, honey-jar 0.22, teacup 0.25; the bulb is hot, the human flicks the lamp on and off, and the shade traps the heat) |
| drop weights | `{ common: 22, uncommon: 33, rare: 30, legendary: 15 }` (sums to 100; a step richer than Teacup's `{25, 35, 28, 12}`) |

On the lengths: `baseRolls` caps at 6 rolls above 240 min, so a 48 h
trip gives the same 6 rolls as a 24 h one — the longer trip is for
the trip XP (`tripXp` scales with minutes), not for more drops.

On the level: 30 follows the place ladder (fruit 1, bin 3, picnic 6,
compost 10, flower-pot 14, honey-jar 18, teacup 22, bookshelf 26).
If the parallel Bookshelf proposal does not land, the team can
renumber this place to 26 — nothing else in this proposal depends on
the number.

Names (`[en, zh-Hans, zh-Hant, ko, tr, es]`):

| lang | name |
|---|---|
| English | Desk Lamp |
| 简体中文 | 台灯 |
| 繁體中文 | 檯燈 |
| 한국어 | 책상 스탠드 |
| Türkçe | Masa lambası |
| Español | Lámpara de escritorio |

Why it fits a fly's world: a fly is drawn to light — it is the
oldest fly cliché there is, and a desk lamp left on at night is
exactly where a fly ends up. The warm shade is a perch, the bulb is
a beacon, and the desk below is full of crumbs and coffee rings.
It keeps the "household places" theme of the existing places, and it
follows the Teacup: the fly graduates from the cup on the kitchen
table to the lamp on the desk beside it. The danger is the light
itself: the bulb burns, and the human keeps flicking the switch, so
the riskiest place so far fits the richest reward.

## New items

All five drop at the Desk Lamp only.

### hat_lampshade — Lampshade hat (uncommon, hat)

A little warm-yellow lampshade worn as a hat, with a brass finial on
top and a wide brim.
Glyph: 🪔

| lang | name |
|---|---|
| English | Lampshade hat |
| 简体中文 | 灯罩帽 |
| 繁體中文 | 燈罩帽 |
| 한국어 | 전등갓 모자 |
| Türkçe | Abajur şapkası |
| Español | Sombrero de pantalla de lámpara |

### trail_glow — Glow trail (uncommon, trail)

Two wavy ribbons of warm light trailing behind the fly as it walks,
fresh from the bulb.
Glyph: ✨

| lang | name |
|---|---|
| English | Glow trail |
| 简体中文 | 光辉轨迹 |
| 繁體中文 | 光輝軌跡 |
| 한국어 | 빛 자취 |
| Türkçe | Parıltı izi |
| Español | Estela luminosa |

### bubble_lightbulb — Lightbulb bubble (rare, bubble)

A round warm-yellow bulb bubble with a glowing filament inside and a
screw base at the bottom — a lightbulb, as a bubble.
Glyph: 💡

`colors: { bg: "#ffe9a3", ink: "#6b4a00" }` — every bubble skin
needs them (`expeditionstest.ts` checks it); warm bulb-yellow fill,
dark amber ink, like the peach bubble's `#ffb38a` / `#2a1306`.

| lang | name |
|---|---|
| English | Lightbulb bubble |
| 简体中文 | 灯泡气泡 |
| 繁體中文 | 燈泡氣泡 |
| 한국어 | 전구 거품 |
| Türkçe | Ampul balonu |
| Español | Burbuja de bombilla |

### acc_switch — Lamp switch (common, acc)

A little cream toggle switch the fly carries, brass lever in the
middle — the thing that turns the light on.
Glyph: 🔘

| lang | name |
|---|---|
| English | Lamp switch |
| 简体中文 | 灯开关 |
| 繁體中文 | 燈開關 |
| 한국어 | 램프 스위치 |
| Türkçe | Lamba düğmesi |
| Español | Interruptor de lámpara |

### wings_light — Light wings (legendary, wings)

Glowing amber wings, warm and bright — the chase item for the
highest place so far. Every place except the Fruit Bowl has a
legendary (bin has the Bin King crown, picnic the Golden wings,
compost the Firefly trail, flower-pot the Pollen wings, honey-jar
the Honey wings, teacup the Sugar wings); the Desk Lamp's legendary
weight (15) needs one.
Glyph: 🌟

| lang | name |
|---|---|
| English | Light wings |
| 简体中文 | 光之翼 |
| 繁體中文 | 光之翼 |
| 한국어 | 빛 날개 |
| Türkçe | Işık kanatları |
| Español | Alas de luz |

## Set: Light set

| field | value |
|---|---|
| id | `light` |
| pieces | `hat_lampshade` + `trail_glow` + `bubble_lightbulb` (3 pieces) |

| lang | name |
|---|---|
| English | Light set |
| 简体中文 | 灯光套装 |
| 繁體中文 | 燈光套裝 |
| 한국어 | 조명 세트 |
| Türkçe | Işık seti |
| Español | Conjunto de luz |

Set bonus idea, as a request for the team rather than a claim:
wearing all three could play a warm-glow idle animation — light
pulsing softly around the fly. That needs new code (sets today only
toggle one shared `set` class), so it is a suggestion, not part of
this proposal.

## Art

| file | what it shows |
|---|---|
| `flypet/public/items/hat_lampshade.png` | warm-yellow lampshade hat, brass finial, wide brim |
| `flypet/public/items/trail_glow.png` | two wavy warm glow ribbons rising |
| `flypet/public/items/bubble_lightbulb.png` | round warm-yellow bulb bubble, filament, screw base |
| `flypet/public/items/acc_switch.png` | cream toggle switch plate, brass lever |
| `flypet/public/items/wings_light.png` | two glowing amber wings, gold, sparkles |

All five are 32x32 RGBA, drawn on a 16x16 grid and scaled 2x, dark
`#1b1b1b` outline, no semi-transparent pixels — the same grid as the
existing items.

## Wire-in data (for `mine/src/expeditionsdata.ts`)

Copy-paste, in the same shape as the existing places and items:

```ts
// PLACES — add after bookshelf:
{ id: "desk-lamp", level: 30, lengths: [1440, 2880], risk: 0.30, weights: { common: 22, uncommon: 33, rare: 30, legendary: 15 },
  names: ["Desk Lamp", "台灯", "檯燈", "책상 스탠드", "Masa lambası", "Lámpara de escritorio"] },

// ITEMS — add after the Bookshelf items:
{ id: "hat_lampshade", slot: "hat", rarity: "uncommon", places: ["desk-lamp"], set: "light", glyph: "🪔",
  names: ["Lampshade hat", "灯罩帽", "燈罩帽", "전등갓 모자", "Abajur şapkası", "Sombrero de pantalla de lámpara"] },
{ id: "trail_glow", slot: "trail", rarity: "uncommon", places: ["desk-lamp"], set: "light", glyph: "✨",
  names: ["Glow trail", "光辉轨迹", "光輝軌跡", "빛 자취", "Parıltı izi", "Estela luminosa"] },
{ id: "bubble_lightbulb", slot: "bubble", rarity: "rare", places: ["desk-lamp"], set: "light", glyph: "💡",
  colors: { bg: "#ffe9a3", ink: "#6b4a00" },
  names: ["Lightbulb bubble", "灯泡气泡", "燈泡氣泡", "전구 거품", "Ampul balonu", "Burbuja de bombilla"] },
{ id: "acc_switch", slot: "acc", rarity: "common", places: ["desk-lamp"], glyph: "🔘",
  names: ["Lamp switch", "灯开关", "燈開關", "램프 스위치", "Lamba düğmesi", "Interruptor de lámpara"] },
{ id: "wings_light", slot: "wings", rarity: "legendary", places: ["desk-lamp"], glyph: "🌟",
  names: ["Light wings", "光之翼", "光之翼", "빛 날개", "Işık kanatları", "Alas de luz"] },

// SETS — add after bookshelf:
{ id: "light", names: ["Light set", "灯光套装", "燈光套裝", "조명 세트", "Işık seti", "Conjunto de luz"] },
```

## Translations

The English names are final and use sentence case like the existing
items ("Leaf hat", "Cherry hat", "Teacup hat" — not "Teacup Hat").
The other five languages are best effort and **need a native review**
before wiring in — flagged here rather than claimed as
native-quality. Turkish follows the possessive-suffix rule from
`proposals/names-tr.md` (`Masa lambası`, `Abajur şapkası`,
`Parıltı izi`, `Ampul balonu`, `Lamba düğmesi`, `Işık kanatları`).

## Checklist (issue #55)

- [x] One new place, with names in 6 languages, trip lengths in minutes, risk as a swat chance, drop weights per rarity, and why it fits
- [x] A themed set of 5 items for it (3-piece set + 1 extra + 1 legendary), each with id, slot, rarity, drop place, and names in 6 languages
- [x] `bubble_lightbulb` carries `colors {bg, ink}` like every other bubble skin
- [x] Art: a 32x32 PNG per item in `flypet/public/items/`, named by id, drawn on a 16x16 grid and scaled 2x, dark `#1b1b1b` outline, no semi-transparent pixels
- [x] Wire-in data block with the exact `Place` / `Item` / set entries for `expeditionsdata.ts`
- [x] No overlap with the merged Flower Pot (#75) / Bin set (#76) / Teacup (#137) proposals, the open Honey Jar (#81), or the parallel Bookshelf proposal: different place, different items, different ids
- [x] Fly-themed, nothing branded, nothing copied from another game
- [x] New files only — no code touched, no existing file changed
