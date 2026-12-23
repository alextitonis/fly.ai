# Expedition proposal: Bookshelf (issue #55)

One new place plus five items that drop there, including a 3-piece
**Book set** and one legendary. All ids, slots and rarities use the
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
Bin set proposal (#76), the merged Teacup proposal (#137), or the open
Honey Jar proposal (#81) — different place, different items,
different ids.

## New place: Bookshelf

| field | value |
|---|---|
| id | `bookshelf` |
| level | 26 (the next step after Teacup at level 22, merged PR #137) |
| trip lengths | `[2880, 4320]` minutes (48 h / 72 h) |
| risk | 0.28 — the chance of being swatted, before Guard (fruit 0, bin 0.08, picnic 0.12, compost 0.15, flower-pot 0.18, honey-jar 0.22, teacup 0.25; the reader closes the book, dusts the shelf, and the shelf is the highest place in the room) |
| drop weights | `{ common: 22, uncommon: 35, rare: 30, legendary: 13 }` (sums to 100; a step richer than Teacup's `{25, 35, 28, 12}`) |

On the lengths: `baseRolls` caps at 6 rolls above 240 min, so a 72 h
trip gives the same 6 rolls as a 48 h one — the longer trip is for
the trip XP (`tripXp` scales with minutes), not for more drops.

On the level: 26 follows the place ladder (fruit 1, bin 3, picnic 6,
compost 10, flower-pot 14, honey-jar 18, teacup 22). If the open Honey
Jar proposal (#81) does not land, the team can renumber this place to
18 — nothing else in this proposal depends on the number.

Names (`[en, zh-Hans, zh-Hant, ko, tr, es]`):

| lang | name |
|---|---|
| English | Bookshelf |
| 简体中文 | 书架 |
| 繁體中文 | 書架 |
| 한국어 | 책장 |
| Türkçe | Kitaplık |
| Español | Estantería |

Why it fits a fly's world: a bookshelf is paper, ink and glue — a
fly's pantry — and a fly reading over the reader's shoulder is a
classic. It keeps the "household places" theme of the existing
places, and it follows the Teacup: the fly graduates from the cup on
the table to the shelf above it. The danger is the reader itself: the
book gets closed, the shelf gets dusted, and there is nowhere higher
to run, so the riskiest place so far fits the richest reward.

## New items

All five drop at the Bookshelf only.

### hat_dust — Dust-jacket hat (uncommon, hat)

A hardcover book worn as a hat, blue dust jacket with a gold title
band, cream pages peeking out at the bottom.
Glyph: 📖

| lang | name |
|---|---|
| English | Dust-jacket hat |
| 简体中文 | 护封帽 |
| 繁體中文 | 護封帽 |
| 한국어 | 책 커버 모자 |
| Türkçe | Kitap kabı şapkası |
| Español | Sombrero de sobrecubierta |

### trail_bookmark — Bookmark trail (uncommon, trail)

A red ribbon bookmark trailing behind the fly as it walks, gold band
near the top, swallowtail cut at the end.
Glyph: 🔖

| lang | name |
|---|---|
| English | Bookmark trail |
| 简体中文 | 书签轨迹 |
| 繁體中文 | 書籤軌跡 |
| 한국어 | 책갈피 자취 |
| Türkçe | Kitap ayracı izi |
| Español | Estela de marcapáginas |

### bubble_ink — Ink bubble (rare, bubble)

A round bubble of deep ink blue with a pale highlight — ink, as a
bubble.
Glyph: 🫧

`colors: { bg: "#22304f", ink: "#dfe6f2" }` — every bubble skin
needs them (`expeditionstest.ts` checks it); deep ink-blue fill,
pale ink, like the peach bubble's `#ffb38a` / `#2a1306`.

| lang | name |
|---|---|
| English | Ink bubble |
| 简体中文 | 墨水气泡 |
| 繁體中文 | 墨水氣泡 |
| 한국어 | 잉크 말풍선 |
| Türkçe | Mürekkep balonu |
| Español | Burbuja de tinta |

### acc_spectacles — Spectacles (common, acc)

Round reading glasses the fly wears, pale blue lenses with a white
glint, bridge and temple arms.
Glyph: 👓

| lang | name |
|---|---|
| English | Spectacles |
| 简体中文 | 眼镜 |
| 繁體中文 | 眼鏡 |
| 한국어 | 안경 |
| Türkçe | Gözlük |
| Español | Gafas |

### wings_paper — Paper-plane wings (legendary, wings)

Two folded paper-plane wings, white with grey fold lines — the chase
item for the highest place so far. Every place except the Fruit Bowl
has a legendary (bin has the Bin King crown, picnic the Golden wings,
compost the Firefly trail, flower-pot the Pollen wings, honey-jar the
Honey wings, teacup the Sugar wings); the Bookshelf's legendary
weight (13) needs one.
Glyph: ✈️

| lang | name |
|---|---|
| English | Paper-plane wings |
| 简体中文 | 纸飞机翅膀 |
| 繁體中文 | 紙飛機翅膀 |
| 한국어 | 종이비행기 날개 |
| Türkçe | Kâğıt uçak kanatları |
| Español | Alas de avión de papel |

## Set: Book set

| field | value |
|---|---|
| id | `book` |
| pieces | `hat_dust` + `trail_bookmark` + `bubble_ink` (3 pieces) |

| lang | name |
|---|---|
| English | Book set |
| 简体中文 | 书籍套装 |
| 繁體中文 | 書籍套裝 |
| 한국어 | 책 세트 |
| Türkçe | Kitap seti |
| Español | Conjunto de libros |

Set bonus idea, as a request for the team rather than a claim:
wearing all three could play a page-turn idle animation — pages
fluttering around the fly. That needs new code (sets today only
toggle one shared `set` class), so it is a suggestion, not part of
this proposal.

## Art

| file | what it shows |
|---|---|
| `flypet/public/items/hat_dust.png` | blue hardcover book hat, gold title band, cream pages |
| `flypet/public/items/trail_bookmark.png` | red ribbon bookmark, gold band, swallowtail cut |
| `flypet/public/items/bubble_ink.png` | round deep ink-blue bubble, pale highlight |
| `flypet/public/items/acc_spectacles.png` | round glasses, pale blue lenses, white glint |
| `flypet/public/items/wings_paper.png` | two folded paper-plane wings, white, grey fold lines |

All five are 32x32 RGBA, drawn on a 16x16 grid and scaled 2x, dark
`#1b1b1b` outline, no semi-transparent pixels — the same grid as the
existing items.

## Wire-in data (for `mine/src/expeditionsdata.ts`)

Copy-paste, in the same shape as the existing places and items:

```ts
// PLACES — add after teacup:
{ id: "bookshelf", level: 26, lengths: [2880, 4320], risk: 0.28, weights: { common: 22, uncommon: 35, rare: 30, legendary: 13 },
  names: ["Bookshelf", "书架", "書架", "책장", "Kitaplık", "Estantería"] },

// ITEMS — add after the Teacup items:
{ id: "hat_dust", slot: "hat", rarity: "uncommon", places: ["bookshelf"], set: "book", glyph: "📖",
  names: ["Dust-jacket hat", "护封帽", "護封帽", "책 커버 모자", "Kitap kabı şapkası", "Sombrero de sobrecubierta"] },
{ id: "trail_bookmark", slot: "trail", rarity: "uncommon", places: ["bookshelf"], set: "book", glyph: "🔖",
  names: ["Bookmark trail", "书签轨迹", "書籤軌跡", "책갈피 자취", "Kitap ayracı izi", "Estela de marcapáginas"] },
{ id: "bubble_ink", slot: "bubble", rarity: "rare", places: ["bookshelf"], set: "book", glyph: "🫧",
  colors: { bg: "#22304f", ink: "#dfe6f2" },
  names: ["Ink bubble", "墨水气泡", "墨水氣泡", "잉크 말풍선", "Mürekkep balonu", "Burbuja de tinta"] },
{ id: "acc_spectacles", slot: "acc", rarity: "common", places: ["bookshelf"], glyph: "👓",
  names: ["Spectacles", "眼镜", "眼鏡", "안경", "Gözlük", "Gafas"] },
{ id: "wings_paper", slot: "wings", rarity: "legendary", places: ["bookshelf"], glyph: "✈️",
  names: ["Paper-plane wings", "纸飞机翅膀", "紙飛機翅膀", "종이비행기 날개", "Kâğıt uçak kanatları", "Alas de avión de papel"] },

// SETS — add after tea:
{ id: "book", names: ["Book set", "书籍套装", "書籍套裝", "책 세트", "Kitap seti", "Conjunto de libros"] },
```

## Translations

The English names are final and use sentence case like the existing
items ("Leaf hat", "Cherry hat", "Dust-jacket hat" — not "Dust-Jacket
Hat"). The other five languages are best effort and **need a native
review** before wiring in — flagged here rather than claimed as
native-quality. Turkish follows the possessive-suffix rule from
`proposals/names-tr.md` (`Kitap kabı şapkası`,
`Kâğıt uçak kanatları`, `Kitap ayracı izi`, `Mürekkep balonu`).

## Checklist (issue #55)

- [x] One new place, with names in 6 languages, trip lengths in minutes, risk as a swat chance, drop weights per rarity, and why it fits
- [x] A themed set of 5 items for it (3-piece set + 1 extra + 1 legendary), each with id, slot, rarity, drop place, and names in 6 languages
- [x] `bubble_ink` carries `colors: {bg, ink}` like every other bubble skin
- [x] Art: a 32x32 PNG per item in `flypet/public/items/`, named by id, drawn on a 16x16 grid and scaled 2x, dark `#1b1b1b` outline, no semi-transparent pixels
- [x] Wire-in data block with the exact `Place` / `Item` / set entries for `expeditionsdata.ts`
- [x] No overlap with the merged Flower Pot (#75) / Bin set (#76) / Teacup (#137) proposals or the open Honey Jar (#81): different place, different items, different ids
- [x] Fly-themed, nothing branded, nothing copied from another game
- [x] New files only — no code touched, no existing file changed
