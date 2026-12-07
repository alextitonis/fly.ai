# Expedition proposal: Teacup (issue #55)

One new place plus five items that drop there, including a 3-piece
**Tea set** and one legendary. All ids, slots and rarities use the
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
Bin set proposal (#76), or the open Honey Jar proposal (#81) —
different place, different items, different ids.

## New place: Teacup

| field | value |
|---|---|
| id | `teacup` |
| level | 22 (the next step after Honey Jar at level 18, open PR #81) |
| trip lengths | `[1440, 2880]` minutes (24 h / 48 h) |
| risk | 0.25 — the chance of being swatted, before Guard (fruit 0, bin 0.08, picnic 0.12, compost 0.15, flower-pot 0.18, honey-jar 0.22; the tea is hot, the human lifts the cup to drink, and the spoon stirs) |
| drop weights | `{ common: 25, uncommon: 35, rare: 28, legendary: 12 }` (sums to 100; a step richer than Honey Jar's `{30, 35, 25, 10}`) |

On the lengths: `baseRolls` caps at 6 rolls above 240 min, so a 48 h
trip gives the same 6 rolls as a 24 h one — the longer trip is for
the trip XP (`tripXp` scales with minutes), not for more drops.

On the level: 22 follows the place ladder (fruit 1, bin 3, picnic 6,
compost 10, flower-pot 14, honey-jar 18). If the open Honey Jar
proposal (#81) does not land, the team can renumber this place to 18
— nothing else in this proposal depends on the number.

Names (`[en, zh-Hans, zh-Hant, ko, tr, es]`):

| lang | name |
|---|---|
| English | Teacup |
| 简体中文 | 茶杯 |
| 繁體中文 | 茶杯 |
| 한국어 | 찻잔 |
| Türkçe | Çay fincanı |
| Español | Taza de té |

Why it fits a fly's world: a fly lands on the rim of a teacup —
tea and sugar are a fly's dream food, and a chipped cup on the
kitchen table is a classic fly hangout. It keeps the "household
places" theme of the existing places, and it follows the Honey Jar:
the fly graduates from the jar on the shelf to the cup on the table
below it. The danger is the tea itself: it is hot, and the human
keeps picking the cup up, so the riskiest place so far fits the
richest reward.

## New items

All five drop at the Teacup only.

### hat_teacup — Teacup hat (uncommon, hat)

A little white teacup worn as a hat, tea-brown inside, with a handle
and a saucer brim.
Glyph: 🍵

| lang | name |
|---|---|
| English | Teacup hat |
| 简体中文 | 茶杯帽 |
| 繁體中文 | 茶杯帽 |
| 한국어 | 찻잔 모자 |
| Türkçe | Çay fincanı şapkası |
| Español | Sombrero de taza de té |

### trail_steam — Steam trail (uncommon, trail)

Pale steam curls drifting up behind the fly as it walks, fresh off
the hot tea.
Glyph: ♨️

| lang | name |
|---|---|
| English | Steam trail |
| 简体中文 | 蒸汽轨迹 |
| 繁體中文 | 蒸汽軌跡 |
| 한국어 | 김 자취 |
| Türkçe | Buhar izi |
| Español | Estela de vapor |

### bubble_tea — Bubble tea (rare, bubble)

A round milky-tea bubble with dark tapioca pearls at the bottom and
a pale highlight — bubble tea, as a bubble.
Glyph: 🧋

`colors: { bg: "#e8cfa8", ink: "#4a2c14" }` — every bubble skin
needs them (`expeditionstest.ts` checks it); milky-tea fill, dark
tea-brown ink, like the peach bubble's `#ffb38a` / `#2a1306`.

| lang | name |
|---|---|
| English | Bubble tea |
| 简体中文 | 珍珠奶茶 |
| 繁體中文 | 珍珠奶茶 |
| 한국어 | 버블티 |
| Türkçe | Çay balonu |
| Español | Burbuja de té |

### acc_sugar — Sugar cube (common, acc)

A white sugar cube the fly carries, the sweetest thing in the cup.
Glyph: 🍬

| lang | name |
|---|---|
| English | Sugar cube |
| 简体中文 | 方糖 |
| 繁體中文 | 方糖 |
| 한국어 | 각설탕 |
| Türkçe | Küp şeker |
| Español | Terrón de azúcar |

### wings_sugar — Sugar wings (legendary, wings)

Crystalline sugar wings, pale and sparkling — the chase item for
the highest place so far. Every place except the Fruit Bowl has a
legendary (bin has the Bin King crown, picnic the Golden wings,
compost the Firefly trail, flower-pot the Pollen wings, honey-jar
the Honey wings); the Teacup's legendary weight (12) needs one.
Glyph: ❄️

| lang | name |
|---|---|
| English | Sugar wings |
| 简体中文 | 糖翅膀 |
| 繁體中文 | 糖翅膀 |
| 한국어 | 설탕 날개 |
| Türkçe | Şeker kanatları |
| Español | Alas de azúcar |

## Set: Tea set

| field | value |
|---|---|
| id | `tea` |
| pieces | `hat_teacup` + `trail_steam` + `bubble_tea` (3 pieces) |

| lang | name |
|---|---|
| English | Tea set |
| 简体中文 | 茶具套装 |
| 繁體中文 | 茶具套裝 |
| 한국어 | 차 세트 |
| Türkçe | Çay seti |
| Español | Conjunto té |

Set bonus idea, as a request for the team rather than a claim:
wearing all three could play a fresh-brewed idle animation — steam
curls rising around the fly. That needs new code (sets today only
toggle one shared `set` class), so it is a suggestion, not part of
this proposal.

## Art

| file | what it shows |
|---|---|
| `flypet/public/items/hat_teacup.png` | white teacup hat, tea-brown inside, handle, saucer brim |
| `flypet/public/items/trail_steam.png` | two pale steam curls rising |
| `flypet/public/items/bubble_tea.png` | round milky-tea bubble, dark tapioca pearls, pale highlight |
| `flypet/public/items/acc_sugar.png` | white isometric sugar cube, grey shaded sides |
| `flypet/public/items/wings_sugar.png` | two crystalline sugar wings, pale pink-white, sparkles |

All five are 32x32 RGBA, drawn on a 16x16 grid and scaled 2x, dark
`#1b1b1b` outline, no semi-transparent pixels — the same grid as the
existing items.

## Wire-in data (for `mine/src/expeditionsdata.ts`)

Copy-paste, in the same shape as the existing places and items:

```ts
// PLACES — add after honey-jar:
{ id: "teacup", level: 22, lengths: [1440, 2880], risk: 0.25, weights: { common: 25, uncommon: 35, rare: 28, legendary: 12 },
  names: ["Teacup", "茶杯", "茶杯", "찻잔", "Çay fincanı", "Taza de té"] },

// ITEMS — add after the Honey Jar items:
{ id: "hat_teacup", slot: "hat", rarity: "uncommon", places: ["teacup"], set: "tea", glyph: "🍵",
  names: ["Teacup hat", "茶杯帽", "茶杯帽", "찻잔 모자", "Çay fincanı şapkası", "Sombrero de taza de té"] },
{ id: "trail_steam", slot: "trail", rarity: "uncommon", places: ["teacup"], set: "tea", glyph: "♨️",
  names: ["Steam trail", "蒸汽轨迹", "蒸汽軌跡", "김 자취", "Buhar izi", "Estela de vapor"] },
{ id: "bubble_tea", slot: "bubble", rarity: "rare", places: ["teacup"], set: "tea", glyph: "🧋",
  colors: { bg: "#e8cfa8", ink: "#4a2c14" },
  names: ["Bubble tea", "珍珠奶茶", "珍珠奶茶", "버블티", "Çay balonu", "Burbuja de té"] },
{ id: "acc_sugar", slot: "acc", rarity: "common", places: ["teacup"], glyph: "🍬",
  names: ["Sugar cube", "方糖", "方糖", "각설탕", "Küp şeker", "Terrón de azúcar"] },
{ id: "wings_sugar", slot: "wings", rarity: "legendary", places: ["teacup"], glyph: "❄️",
  names: ["Sugar wings", "糖翅膀", "糖翅膀", "설탕 날개", "Şeker kanatları", "Alas de azúcar"] },

// SETS — add after honey:
{ id: "tea", names: ["Tea set", "茶具套装", "茶具套裝", "차 세트", "Çay seti", "Conjunto té"] },
```

## Translations

The English names are final and use sentence case like the existing
items ("Leaf hat", "Cherry hat", "Teacup hat" — not "Teacup Hat").
The other five languages are best effort and **need a native review**
before wiring in — flagged here rather than claimed as
native-quality. Turkish follows the possessive-suffix rule from
`proposals/names-tr.md` (`Çay balonu`, `Şeker kanatları`,
`Buhar izi`, `Çay fincanı şapkası`).

## Checklist (issue #55)

- [x] One new place, with names in 6 languages, trip lengths in minutes, risk as a swat chance, drop weights per rarity, and why it fits
- [x] A themed set of 5 items for it (3-piece set + 1 extra + 1 legendary), each with id, slot, rarity, drop place, and names in 6 languages
- [x] `bubble_tea` carries `colors {bg, ink}` like every other bubble skin
- [x] Art: a 32x32 PNG per item in `flypet/public/items/`, named by id, drawn on a 16x16 grid and scaled 2x, dark `#1b1b1b` outline, no semi-transparent pixels
- [x] Wire-in data block with the exact `Place` / `Item` / set entries for `expeditionsdata.ts`
- [x] No overlap with the merged Flower Pot (#75) / Bin set (#76) proposals or the open Honey Jar (#81): different place, different items, different ids
- [x] Fly-themed, nothing branded, nothing copied from another game
- [x] New files only — no code touched, no existing file changed
