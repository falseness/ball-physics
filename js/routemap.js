// TASK-179: level route map data (concept artifacts/concepts/routemap/305-wall-full.png).
// Data only: nothing here draws. All coordinates are in the 1280x800 logical game space.
//
// slots[id] = [cx, top, w, s]: platform centre x, platform top y, platform width, flag scale. Every
// slot is hand-placed: the concept's 27 slots (305: start 1-2, left side 3-11, right side 12-19, floor
// 20-27) are kept, rows were widened by hand to fit the 22 portal levels at HEAD plus spares, and a
// top row R4 holds the spare main-branch slots. TASK-349: M28, the top-left row L4 (M29-M34) and the left column
// (M35-M39) make room for 34 portal levels plus 4 spares.
// branches: the slot order of each branch. Levels are given to slots in play order (TASK-177):
//   start = the first two levels (srcId 1, 2), main = the levels with portals (left side of the
//   central wall climbing L1 -> L2 -> L3, through portal A/B, then R1 -> R2 -> R3 -> R4 on the right),
//   extra = the remaining (non-portal) levels on the floor row. Unused main slots are spares.
// obstacles: decorative course objects, each with its geometry (see ROUTEMAP_KINDS below).
// hops: [from, to, via]: one per consecutive slot pair of each branch plus S2 -> X1 and S2 -> M1.
//   via = optional bank/bounce points [x, y]; 'gap' marks the portal crossing (no line drawn there).
const ROUTEMAP = (() =>
{
    const MAIN_S = 0.58, EXTRA_S = 0.56, W = 60
    const slots = {
        // start (concept 1, 2)
        S1: [70, 735, W, MAIN_S], S2: [180, 690, W, MAIN_S],
        // main, left of the wall. L1 low row left -> right (hurdles), concept 3-5
        M1: [260, 610, W, MAIN_S], M2: [365, 590, W, MAIN_S], M3: [470, 610, W, MAIN_S], M4: [575, 590, W, MAIN_S],
        // L2 middle row right -> left under the gated ceiling, concept 6-8
        M5: [575, 460, W, MAIN_S], M6: [470, 440, W, MAIN_S], M7: [365, 460, W, MAIN_S], M8: [260, 440, W, MAIN_S],
        // L3 high row left -> right, last one hops into portal A, concept 9-11
        M9: [280, 310, W, MAIN_S], M10: [375, 290, W, MAIN_S], M11: [470, 310, W, MAIN_S], M12: [565, 290, W, MAIN_S],
        // main, right of the wall. R1 low row left -> right from portal B, concept 12-15
        M13: [720, 610, W, MAIN_S], M14: [840, 590, W, MAIN_S], M15: [960, 610, W, MAIN_S], M16: [1080, 590, W, MAIN_S],
        // R2 middle row right -> left (bank off the side wall into it, spring out of it), concept 16-18
        M17: [1150, 440, W, MAIN_S], M18: [1040, 420, W, MAIN_S], M19: [930, 440, W, MAIN_S], M20: [820, 420, W, MAIN_S],
        // R3 upper row left -> right, concept 19
        M21: [790, 260, W, MAIN_S], M22: [900, 240, W, MAIN_S], M23: [1010, 260, W, MAIN_S],
        // R4 top row right -> left (spares at HEAD)
        M24: [1160, 130, W, MAIN_S], M25: [1050, 110, W, MAIN_S], M26: [940, 130, W, MAIN_S], M27: [830, 110, W, MAIN_S],
        // TASK-349: room for 20 more portal levels (spares at HEAD). R4 runs on left of M27 to M28 above bumper_R3,
        // then hops over the top of the central wall into L4, the top row left of the wall right -> left,
        // and down the left column C (x 100) towards the start.
        M28: [720, 120, W, MAIN_S],
        M29: [580, 150, W, MAIN_S], M30: [500, 130, W, MAIN_S], M31: [420, 150, W, MAIN_S], M32: [340, 130, W, MAIN_S],
        M33: [260, 150, W, MAIN_S], M34: [180, 130, W, MAIN_S],
        M35: [100, 230, W, MAIN_S], M36: [100, 330, W, MAIN_S], M37: [100, 430, W, MAIN_S], M38: [100, 530, W, MAIN_S],
        M39: [100, 630, W, MAIN_S],
        // extra, floor row left -> right, concept 20-27
        X1: [300, 745, W, EXTRA_S], X2: [418, 727, W, EXTRA_S], X3: [536, 745, W, EXTRA_S], X4: [654, 727, W, EXTRA_S],
        X5: [772, 745, W, EXTRA_S], X6: [890, 727, W, EXTRA_S], X7: [1008, 745, W, EXTRA_S], X8: [1126, 727, W, EXTRA_S]
    }
    const branches = {
        start: ['S1', 'S2'],
        main: ['M1', 'M2', 'M3', 'M4', 'M5', 'M6', 'M7', 'M8', 'M9', 'M10', 'M11', 'M12', 'M13', 'M14',
            'M15', 'M16', 'M17', 'M18', 'M19', 'M20', 'M21', 'M22', 'M23', 'M24', 'M25', 'M26', 'M27',
            'M28', 'M29', 'M30', 'M31', 'M32', 'M33', 'M34', 'M35', 'M36', 'M37', 'M38', 'M39'],
        extra: ['X1', 'X2', 'X3', 'X4', 'X5', 'X6', 'X7', 'X8']
    }
    // central wall (concept: x 628, w 24, y 60; bottom raised 680 -> 650 to clear the floor-row flag X4)
    const wall = { x: 628, y: 60, w: 24, h: 590 }
    // portal openings: centre, facing normal, half height. A high on the left face, B low on the right face.
    const portals = [
        { name: 'A', x: 626, y: 236, nx: -1, ny: 0, h: 26 },
        { name: 'B', x: 654, y: 560, nx: 1, ny: 0, h: 26 }
    ]
    // kinds: hurdle / gate / ceiling / sidewall / pad = line {x1, y1, x2, y2, w (stroke width)};
    // gate.ceiling names its ceiling beam; bumper = circle {x, y, r}; spring = {x, y (base), h, w (half)};
    // block = rect {x, y, w, h}.
    const obstacles = [
        // L1 hurdles (M1-M2, M2-M3): x = midpoint, from min top - 20 down 46
        { id: 'hurdle_L1a', kind: 'hurdle', x1: 312.5, y1: 570, x2: 312.5, y2: 616, w: 3 },
        { id: 'hurdle_L1b', kind: 'hurdle', x1: 417.5, y1: 570, x2: 417.5, y2: 616, w: 3 },
        // L2 ceiling beam and its gates (M5-M6, M6-M7): from the beam down to min top - 58
        { id: 'ceiling_L', kind: 'ceiling', x1: 260, y1: 345, x2: 610, y2: 345, w: 2.5 },
        { id: 'gate_L2a', kind: 'gate', ceiling: 'ceiling_L', x1: 522.5, y1: 345, x2: 522.5, y2: 382, w: 3 },
        { id: 'gate_L2b', kind: 'gate', ceiling: 'ceiling_L', x1: 417.5, y1: 345, x2: 417.5, y2: 382, w: 3 },
        // bumper banking M8 -> M9 (concept 232,388 r20, moved left/up to clear M8's flag)
        { id: 'bumper_L', kind: 'bumper', x: 210, y: 375, r: 18 },
        // R1 hurdles (M13-M14, M15-M16) and the tilted pad under M14-M15
        { id: 'hurdle_R1a', kind: 'hurdle', x1: 780, y1: 570, x2: 780, y2: 616, w: 3 },
        { id: 'hurdle_R1b', kind: 'hurdle', x1: 1020, y1: 570, x2: 1020, y2: 616, w: 3 },
        { id: 'pad_R1', kind: 'pad', x1: 900 - 16 * Math.cos(-0.25), y1: 645 - 16 * Math.sin(-0.25),
            x2: 900 + 16 * Math.cos(-0.25), y2: 645 + 16 * Math.sin(-0.25), w: 3, angle: -0.25 },
        // side wall for the M16 -> M17 bank shot
        { id: 'sidewall_R', kind: 'sidewall', x1: 1215, y1: 430, x2: 1215, y2: 600, w: 3 },
        // R2 ceiling beam and its gate (M17-M18)
        { id: 'ceiling_R', kind: 'ceiling', x1: 860, y1: 330, x2: 1190, y2: 330, w: 2.5 },
        { id: 'gate_R2', kind: 'gate', ceiling: 'ceiling_R', x1: 1095, y1: 330, x2: 1095, y2: 362, w: 3 },
        // spring left of M20, launching up to M21
        { id: 'spring_R2', kind: 'spring', x: 774, y: 422, h: 26, w: 14 },
        // decorative bumpers (concept 760,250 / 1150,200; the first moved off M21's flag)
        { id: 'bumper_R3', kind: 'bumper', x: 720, y: 170, r: 16 },
        { id: 'bumper_R4', kind: 'bumper', x: 1150, y: 200, r: 14 },
        // floor obstacles between X1-X2, X3-X4, X5-X6, X7-X8
        { id: 'block_X12', kind: 'block', x: 348, y: 752, w: 22, h: 20 },
        { id: 'block_X34', kind: 'block', x: 584, y: 752, w: 22, h: 20 },
        { id: 'block_X56', kind: 'block', x: 820, y: 752, w: 22, h: 20 },
        { id: 'block_X78', kind: 'block', x: 1056, y: 752, w: 22, h: 20 }
    ]
    const hops = [
        ['S1', 'S2'], ['S2', 'M1'], ['S2', 'X1'],
        ['M1', 'M2'], ['M2', 'M3'], ['M3', 'M4'],
        ['M4', 'M5', [[622, 545]]],                 // bank off the wall's left face
        ['M5', 'M6'], ['M6', 'M7'], ['M7', 'M8'],
        ['M8', 'M9', [[230, 366]]],                 // bumper_L
        ['M9', 'M10'], ['M10', 'M11'], ['M11', 'M12'],
        ['M12', 'M13', [[618, 232], 'gap', [664, 560]]], // into A, out of B
        ['M13', 'M14'],
        ['M14', 'M15', [[900, 641]]],               // pad_R1
        ['M15', 'M16'],
        ['M16', 'M17', [[1208, 520]]],              // sidewall_R
        ['M17', 'M18'], ['M18', 'M19'], ['M19', 'M20'],
        ['M20', 'M21', [[774, 392]]],               // spring_R2
        ['M21', 'M22'], ['M22', 'M23'],
        ['M23', 'M24', [[1134, 194]]],              // bumper_R4
        ['M24', 'M25'], ['M25', 'M26'], ['M26', 'M27'],
        ['M27', 'M28'],
        ['M28', 'M29', [[640, 36]]],                // over the top of the central wall
        ['M29', 'M30'], ['M30', 'M31'], ['M31', 'M32'], ['M32', 'M33'], ['M33', 'M34'],
        ['M34', 'M35'], ['M35', 'M36'], ['M36', 'M37'], ['M37', 'M38'], ['M38', 'M39'],
        ['X1', 'X2'],
        ['X2', 'X3', [[477, 768]]],                 // floor bounce
        ['X3', 'X4'],
        ['X4', 'X5', [[713, 768]]],
        ['X5', 'X6'],
        ['X6', 'X7', [[949, 768]]],
        ['X7', 'X8']
    ]
    // box sizes used by the validator and the renderers
    const box = { platformDepth: 12, flagW: 50, flagH: 70 }
    return { slots, branches, wall, portals, obstacles, hops, box }
})()

// Branch of a level by the TASK-177 rule: the first two play-order levels are the start, levels
// with portals are the main branch, the rest the extra branch.
function routeBranch(levels, i)
{
    if (i < 2) return 'start'
    return levels[i].portals && levels[i].portals.length ? 'main' : 'extra'
}

// Slot of every level: {slotId: levelIndex}; each branch fills its slots in play order. A level
// that finds no free slot in its branch is left out (the validator reports it).
function routeAssign(levels, map = ROUTEMAP)
{
    const out = {}, next = { start: 0, main: 0, extra: 0 }
    for (let i = 0; i < levels.length; ++i)
    {
        const b = routeBranch(levels, i), id = map.branches[b][next[b]++]
        if (id !== undefined) out[id] = i
    }
    return out
}

// TASK-181: click / tap hit box of a slot = the union of its platform box and its flag box (the same boxes
// tests/visual/map_check.mjs checks for overlaps): [x1, y1, x2, y2] in game coordinates.
function routeSlotBox(id, map = ROUTEMAP)
{
    const [cx, top, w] = map.slots[id], B = map.box, hw = Math.max(w, B.flagW) / 2
    return [cx - hw, top - B.flagH, cx + hw, top + B.platformDepth]
}

// Play-order index of the level whose slot hit box contains (x, y), or -1
function routeLevelAt(levels, x, y, map = ROUTEMAP)
{
    const assign = routeAssign(levels, map)
    for (const id in assign)
    {
        const b = routeSlotBox(id, map)
        if (b[0] < x && x < b[2] && b[1] < y && y < b[3]) return assign[id]
    }
    return -1
}

// Centre of level i's hit box (tests click here), or null when the level has no slot
function routeLevelPoint(levels, i, map = ROUTEMAP)
{
    const assign = routeAssign(levels, map)
    for (const id in assign)
        if (assign[id] === i)
        {
            const b = routeSlotBox(id, map)
            return [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2]
        }
    return null
}

// TASK-182: rect the preview card must never cover for a slot's flag: the routeSlotBox (platform + flag box) grown
// to the drawn flag (js/mapdraw.js mapFlag: pole at cx + 12 s / 0.62, pennant 59 * 64 / 99 s wide, check mark at
// +30 s .. +44 s). [x1, y1, x2, y2] in game coordinates.
function routeFlagRect(id, map = ROUTEMAP)
{
    const [cx, top, w, s] = map.slots[id], b = routeSlotBox(id, map), px = cx + 12 * s / 0.62
    return [Math.min(b[0], px - 16 * s), b[1], Math.max(b[2], px + 46 * s), b[3]]
}

// Slot id of play-order level i, or null
function routeSlotOf(levels, i, map = ROUTEMAP)
{
    const assign = routeAssign(levels, map)
    for (const id in assign)
        if (assign[id] === i) return id
    return null
}

// TASK-258: the route map's 'editor' button (a plain menuButton), placed after the last used slot of the floor row
// (the extra branch, routeAssign), on the floor row to its right: left edge EDITOR_BTN.gap px right of that slot's box
// (routeSlotBox), bottom EDITOR_BTN.lift px above the platform top. It follows the level count. Returns
// {x, y, w, h, rect: [x1, y1, x2, y2], after: slot id}; null when the extra branch has no level.
const ROUTE_EDITOR_BTN = { w: 150, h: 50, gap: 20, lift: 4 }
function routeEditorButton(levels, map = ROUTEMAP)
{
    const assign = routeAssign(levels, map), used = map.branches.extra.filter(id => id in assign)
    if (!used.length) return null
    const after = used[used.length - 1], b = routeSlotBox(after, map), B = ROUTE_EDITOR_BTN
    const x = b[2] + B.gap, y = map.slots[after][1] - B.lift - B.h
    return { x, y, w: B.w, h: B.h, rect: [x, y, x + B.w, y + B.h], after }
}
