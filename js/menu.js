// TASK-255: one centred layout for the pause menu and the level-complete window. menuLayout(kind) is the only
// source of the panel and button rects: menu() / levelCompleted() draw from it and handleClick (index.html)
// hit-tests the same rects. Panel: logo area (js/logo.js, box +10..+390 x +5..+285), then for 'win' the
// 'Level completed!' row, then the buttons (MENU_BTN_W x MENU_BTN_H, MENU_BTN_STEP apart) and a bottom margin;
// the panel is centred horizontally on the logical field (GAME_W / 2); TASK-337: vertically the block from the
// tab's top to the panel's bottom is centred in GAME_H (gap above the tab == gap below the panel, +-1 px rounding).
const MENU_W = 400, MENU_BTN_W = 250, MENU_BTN_H = 50, MENU_BTN_STEP = 85, MENU_LOGO_H = 285, MENU_PAD = 20
// kind 'pause': resume / restart / skip level / Levels / editor (TASK-260; 'skip level' only when a next level
// exists in play order and not in a play-test, otherwise the row is dropped and the panel shrinks).
// kind 'win': next level (not on the last level, not in a play-test) / restart / editor / Levels, under the
// 'Level completed!' row; on the last level a 'Thanks for playing!' row takes the 'next level' slot.
// In a play-test 'editor' is the way back to the editor (editorEndPlaytest).
// TASK-304: in the 'Thanks for playing!' window (last level, not a play-test) the 'editor' label is red
// (MENU_HIGHLIGHT) to point at the editor; every other button label keeps THEME.ink.
// TASK-315: in the normal win window (not the last level, not a play-test) the 'next level' label is MENU_HIGHLIGHT;
// the pause menu's 'skip level' and every other label keep THEME.ink.
// TASK-306: tab = the 'level N' tab (concept levelmenu/02-tab) [x, y, MENU_TAB_W, MENU_TAB_H], centred on the panel,
// its bottom edge MENU_TAB_OVERLAP px below the panel top; label 'level ' + (thisLevel + 1) or 'test level' in a
// play-test. Decoration only: no button, no hit area.
// Returns {panel: [x, y, w, h], tab: [x, y, w, h], tabLabel, logo: [x, y, w, h], buttons: [{id, rect, color}],
// labels: [{text, x, y, size, color}]}.
const MENU_TAB_W = 160, MENU_TAB_H = 38, MENU_TAB_OVERLAP = 4, MENU_TAB_SLANT = 12
const MENU_HIGHLIGHT = THEME.coral  // TASK-304: red label colour of highlighted buttons (last-level 'editor', win 'next level' (TASK-315), editor 'play')
function menuLayout(kind)
{
    const ids = kind == 'win' ? ['restart', 'editor', 'Levels']
        : menuSkipVisible() ? ['resume', 'restart', 'skip level', 'Levels', 'editor'] : ['resume', 'restart', 'Levels', 'editor']
    const rows = []  // [type, value] top to bottom below the logo
    let highlight = null  // id of the button drawn with a MENU_HIGHLIGHT label
    if (kind == 'win')
    {
        rows.push(['label', 'Level completed!', 38, THEME.coral])
        if (playtestLevel)
            ;
        else if (thisLevel + 1 < levels.length)
        {
            rows.push(['button', 'next level'])
            highlight = 'next level'  // TASK-315
        }
        else
        {
            rows.push(['label', 'Thanks for playing!', 34, THEME.soft])
            highlight = 'editor'
        }
    }
    for (const id of ids)
        rows.push(['button', id])
    const h = MENU_LOGO_H + MENU_PAD / 2 + rows.length * MENU_BTN_STEP - (MENU_BTN_STEP - MENU_BTN_H) + MENU_PAD
    const x = Math.round((GAME_W - MENU_W) / 2), y = Math.round((GAME_H - h - MENU_TAB_H + MENU_TAB_OVERLAP) / 2) + MENU_TAB_H - MENU_TAB_OVERLAP
    const bx = x + (MENU_W - MENU_BTN_W) / 2
    const tab = [x + (MENU_W - MENU_TAB_W) / 2, y + MENU_TAB_OVERLAP - MENU_TAB_H, MENU_TAB_W, MENU_TAB_H]
    const out = {panel: [x, y, MENU_W, h], tab, tabLabel: menuTabLabel(), logo: [x + 10, y + 5, MENU_W - 20, MENU_LOGO_H - 5], buttons: [], labels: []}
    rows.forEach((r, i) =>
    {
        const ry = y + MENU_LOGO_H + MENU_PAD / 2 + i * MENU_BTN_STEP
        if (r[0] == 'button')
            out.buttons.push({id: r[1], rect: [bx, ry, MENU_BTN_W, MENU_BTN_H], color: r[1] == highlight ? MENU_HIGHLIGHT : THEME.ink})
        else
            out.labels.push({text: r[1], x: x + MENU_W / 2, y: ry + MENU_BTN_H / 2, size: r[2], color: r[3]})
    })
    return out
}
// TASK-306: text of the menu tab: play-order number (thisLevel + 1, as on the route map) or 'test level'
function menuTabLabel()
{
    return playtestLevel ? 'test level' : 'level ' + (thisLevel + 1)
}
// TASK-260: the pause menu's 'skip level' row: a next level in play order, not in a play-test
function menuSkipVisible()
{
    return !playtestLevel && thisLevel + 1 < levels.length
}
// id of the menuLayout(kind) button under the logical point, or null
function menuButtonAt(kind, coords)
{
    for (const b of menuLayout(kind).buttons)
    {
        const r = b.rect
        if (collisionWithRect(coords[0], coords[1], r[0], r[1], r[0] + r[2], r[1] + r[3]))
            return b.id
    }
    return null
}
// Panel, logo, labels and buttons of menuLayout(kind) (the navy overlay is drawn by the caller)
function drawMenuLayout(kind)
{
    const L = menuLayout(kind)
    glassPanel(...L.panel)
    drawMenuTab(L.tab, L.tabLabel)
    drawLogo(...L.logo)
    for (const t of L.labels)
        menuLabel(t.text, t.x, t.y, t.size, t.color)
    for (const b of L.buttons)
        menuButton(...b.rect, b.id, b.color)
}

// Translucent navy overlay behind the pause menu / level-complete window.
// Leaves a centred THEME-font text state behind (levelCompleted() relies on it).
function eclipse()
{
    let r = bgWindowRect()   // TASK-336: the whole window, so the margins dim with the field
    ctx.fillStyle = 'rgba(4,15,30,0.62)'
    ctx.fillRect(r.x, r.y, r.w, r.h)
    ctx.font = "30px " + THEME.fontStack
    ctx.textAlign = "center"
    ctx.textBaseline = "alphabetic"
}
// Dark glass panel with a 1.5px cyan border and a soft glow
function glassPanel(x, y, w, h)
{
    ctx.save()
    ctx.fillStyle = 'rgba(7,26,48,0.85)'
    ctx.fillRect(x, y, w, h)
    ctx.strokeStyle = THEME.cyan; ctx.lineWidth = 1.5
    ctx.shadowColor = THEME.cyan; ctx.shadowBlur = 10
    ctx.strokeRect(x, y, w, h)
    ctx.restore()
}
// TASK-306: glass trapezoid tab (MENU_TAB_SLANT px slanted sides, cyan glowing outline) with a centred 24 px label
function drawMenuTab(rect, label)
{
    const [x, y, w, h] = rect
    ctx.save()
    ctx.fillStyle = 'rgba(7,26,48,0.92)'
    ctx.strokeStyle = THEME.cyan; ctx.lineWidth = 1.5
    ctx.shadowColor = THEME.cyan; ctx.shadowBlur = 10
    ctx.beginPath()
    ctx.moveTo(x, y + h)
    ctx.lineTo(x + MENU_TAB_SLANT, y)
    ctx.lineTo(x + w - MENU_TAB_SLANT, y)
    ctx.lineTo(x + w, y + h)
    ctx.closePath()
    ctx.fill()
    ctx.stroke()
    ctx.restore()
    menuLabel(label, x + w / 2, y + h / 2 + 2, 24, THEME.ink)
}
// Cyan outlined button rect (same rect the click handler tests) with a handwritten label centred in it
function menuButton(x, y, w, h, label, color = THEME.ink)
{
    ctx.save()
    ctx.fillStyle = 'rgba(130,210,255,0.06)'
    ctx.fillRect(x, y, w, h)
    ctx.strokeStyle = THEME.cyan; ctx.lineWidth = 1.5
    ctx.shadowColor = THEME.cyan; ctx.shadowBlur = 6
    ctx.strokeRect(x, y, w, h)
    ctx.shadowBlur = 0
    menuLabel(label, x + w / 2, y + h / 2, 34, color)
    ctx.restore()
}
function menuLabel(text, x, y, size = 34, color = THEME.ink)
{
    ctx.save()
    ctx.font = size + "px " + THEME.fontStack
    ctx.textAlign = "center"; ctx.textBaseline = "middle"
    ctx.fillStyle = color
    ctx.shadowColor = 'rgba(190,230,255,0.45)'; ctx.shadowBlur = 6
    ctx.fillText(text, x, y)
    ctx.restore()
}
function collisionWithRect(x, y, x1, y1, x2, y2)
{
    return (x1 < x && x < x2 &&
       y1 < y && y < y2)
}

function menu()
{
    if (drawMenu)
    {
        applyViewTransform()
        eclipse()
        drawMenuLayout('pause')
    }
}
function menuIcon()
{
    if (drawMenuIcon)
    {
        const x = menuIconRect[0][0], y = menuIconRect[0][1]
        ctx.save()
        hudBox(x, y)
        ctx.fillStyle = THEME.ink
        ctx.shadowColor = 'rgba(130,210,255,0.6)'; ctx.shadowBlur = 6
        for (let i = 0; i < menuIconLine.length; i += 2)
            ctx.fillRect(x + menuIconLine[i][0], y + menuIconLine[i][1], 53, 8)
        ctx.restore()
    }
}
// 1.5px cyan outlined HUD box with a soft glow (hit areas are computed elsewhere from menuIconRect)
function hudBox(x, y)
{
    ctx.save()
    ctx.strokeStyle = THEME.cyan; ctx.lineWidth = 1.5
    ctx.shadowColor = THEME.cyan; ctx.shadowBlur = 8
    ctx.fillStyle = 'rgba(7,26,48,0.55)'
    ctx.fillRect(x, y, menuIconRect[1][0], menuIconRect[1][1])
    ctx.strokeRect(x, y, menuIconRect[1][0], menuIconRect[1][1])
    ctx.restore()
}
function drawStartIcon()
{
    ctx.save()
    hudBox(menuIconRect[0][0] - 73, menuIconRect[0][1])
    const c = physics ? THEME.physicsOn : THEME.coral
    ctx.fillStyle = c
    ctx.shadowColor = c; ctx.shadowBlur = 8
    ctx.beginPath()
    ctx.moveTo(startIconTriangle[startIconTriangle.length - 1][0], startIconTriangle[startIconTriangle.length - 1][1])
    for (let i = 0; i < startIconTriangle.length; ++i)
        ctx.lineTo(startIconTriangle[i][0], startIconTriangle[i][1])
    ctx.closePath()
    ctx.fill()
    ctx.restore()
}
// 'restart' box: white circular arrow (concept 82 'loop'), drawn only when restartIconVisible()
function drawRestartIcon()
{
    const r = restartIconRect(), cx = r[0] + r[2] / 2, cy = r[1] + r[3] / 2, R = 17
    const a0 = -0.35 * Math.PI, a1 = 1.35 * Math.PI
    ctx.save()
    hudBox(r[0], r[1])
    ctx.strokeStyle = ctx.fillStyle = ctx.shadowColor = THEME.ink
    ctx.shadowBlur = 8
    ctx.lineWidth = 4; ctx.lineCap = 'round'
    ctx.beginPath()
    ctx.arc(cx, cy, R, a0, a1)
    ctx.stroke()
    // filled arrowhead at the arc start, pointing against the arc direction (counter-clockwise)
    const px = cx + R * Math.cos(a0), py = cy + R * Math.sin(a0)
    const tx = Math.sin(a0), ty = -Math.cos(a0)       // tangent pointing backwards along the arc
    const nx = Math.cos(a0), ny = Math.sin(a0)        // radial
    ctx.beginPath()
    ctx.moveTo(px + tx * 9, py + ty * 9)
    ctx.lineTo(px - tx * 3 + nx * 7, py - ty * 3 + ny * 7)
    ctx.lineTo(px - tx * 3 - nx * 7, py - ty * 3 - ny * 7)
    ctx.closePath()
    ctx.fill()
    ctx.restore()
}
// '3x speed' box (concept 14): a double play arrow centred on the box on both axes and a THEME-font '3x' label
// (23 px, centre at x+48, y+49). Off: ink on the cyan hudBox; on (speedMul 3): green on a coral box.
function drawSpeedIcon()
{
    const r = speedIconRect(), x = r[0], y = r[1], cx = x + r[2] / 2, cy = y + r[3] / 2
    const on = speedMul == 3, c = on ? THEME.physicsOn : THEME.ink
    const w = 17, h = 24, step = 14, ax = cx - (step + w) / 2
    ctx.save()
    if (on)
    {
        ctx.fillStyle = 'rgba(255,106,85,0.14)'
        ctx.fillRect(x, y, r[2], r[3])
        ctx.strokeStyle = THEME.coral; ctx.lineWidth = 1.5
        ctx.shadowColor = THEME.coral; ctx.shadowBlur = 14
        ctx.strokeRect(x, y, r[2], r[3])
    }
    else
        hudBox(x, y)
    ctx.restore()
    for (const tx of [ax, ax + step])
    {
        ctx.save()
        ctx.fillStyle = ctx.shadowColor = c; ctx.shadowBlur = 6
        ctx.beginPath()
        ctx.moveTo(tx, cy - h / 2); ctx.lineTo(tx + w, cy); ctx.lineTo(tx, cy + h / 2)
        ctx.closePath()
        ctx.fill()
        ctx.restore()
    }
    ctx.save()
    ctx.font = '23px ' + THEME.fontStack; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'
    ctx.fillStyle = c; ctx.shadowColor = 'rgba(190,230,255,0.45)'; ctx.shadowBlur = 6
    ctx.fillText('3x', x + 48, y + 49)
    ctx.restore()
}
// Line counter option A: one mini line glyph per allowed line; used = coral, free = dashed cyan.
// TASK-302: the row is right-aligned: the last glyph's box (end circle included) ends at GAME_W - 20, the right
// edge of the menu box, and the row grows to the left (before, it started at GAME_W - 120 and ran off-screen
// for lineK >= 4).
const LINESK = {w: 26, h: 10, step: 36, r: 3, cy: 63 + 20 + 30, right: GAME_W - 20}
// glyphs of lineK n: {x1, y1, x2, y2} line end points (circle centres) and box [x1, y1, x2, y2] of the drawn glyph
function linesKGlyphs(n)
{
    const G = LINESK, x0 = G.right - G.r - G.w - (n - 1) * G.step, out = []
    for (let i = 0; i < n; ++i)
    {
        const x1 = x0 + i * G.step, y1 = G.cy + G.h / 2, x2 = x1 + G.w, y2 = G.cy - G.h / 2
        out.push({x1, y1, x2, y2, box: [x1 - G.r, y2 - G.r, x2 + G.r, y1 + G.r]})
    }
    return out
}
function drawLinesK()
{
    const r = LINESK.r, glyphs = linesKGlyphs(curLevel().lineK)
    ctx.save()
    ctx.lineCap = 'round'
    glyphs.forEach(({x1, y1, x2, y2}, i) =>
    {
        const used = i < linesK, c = used ? THEME.coral : THEME.cyan
        const a = Math.atan2(y2 - y1, x2 - x1), dx = Math.cos(a) * r, dy = Math.sin(a) * r
        ctx.strokeStyle = c; ctx.lineWidth = used ? 1.8 : 1.4
        ctx.shadowColor = c; ctx.shadowBlur = 6
        ctx.setLineDash(used ? [] : [3, 3])
        ctx.beginPath(); ctx.moveTo(x1 + dx, y1 + dy); ctx.lineTo(x2 - dx, y2 - dy); ctx.stroke()
        ctx.setLineDash([]); ctx.lineWidth = 1.4
        ctx.beginPath(); ctx.arc(x1, y1, r, 0, Math.PI * 2); ctx.stroke()
        ctx.beginPath(); ctx.arc(x2, y2, r, 0, Math.PI * 2); ctx.stroke()
    })
    ctx.restore()
}
// drawLogo(x, y, w, h): js/logo.js (TASK-265, concept 129)
// Level-1 hint layout (TASK-303): texts [text, size, x, y] (centred, alphabetic baseline), arrows [x1, y1, x2, y2]
// and the target rings [x, y] the player must click. The texts are laid out with measured widths so every text box
// stays >= 8 px from the arrows, arrow heads and rings (shoot scenario guide_l1 checks it).
const GUIDE_LAYOUT = {
    texts: [['Click here', 34, 800, 156], ['and here', 34, 222, 522], ['to draw a line', 30, 222, 554]],
    arrows: [[812, 171, 797, 191], [316, 494, 303, 466]],
    rings: [[790, 206], [300, 450]],
    arrowWidth: 2.6, arrowHead: 10, jitter: 1.2, ringR: 18, ringW: 1.4
}
function guide()
{
    // Level-1 tutorial hints: bright coral handwritten text with a glow pass, hand-drawn
    // arrows and target rings at the points to click. Seeded rng -> identical every frame.
    if (thisLevel == 0 && !playtestLevel)
    {
        const R = sketchRng(1161), col = THEME.coral, L = GUIDE_LAYOUT
        ctx.save()
        ctx.textAlign = 'center'; ctx.textBaseline = 'alphabetic'
        ctx.fillStyle = col; ctx.shadowColor = 'rgba(255,106,85,0.9)'
        for (const blur of [16, 0])
        {
            ctx.shadowBlur = blur
            for (const [text, size, x, y] of L.texts)
            {
                ctx.font = size + 'px ' + THEME.fontStack
                ctx.fillText(text, x, y)
            }
        }
        for (const a of L.arrows) guideArrow(R, a[0], a[1], a[2], a[3], col, L.arrowWidth, L.arrowHead)
        for (const r of L.rings) guideRing(r[0], r[1], col)
        ctx.restore()
    }
}
function guideArrow(R, x1, y1, x2, y2, color, width, head)
{
    ctx.save(); ctx.shadowColor = color; ctx.shadowBlur = 10
    handLine(ctx, R, x1, y1, x2, y2, color, width, 2, GUIDE_LAYOUT.jitter, 0)
    arrowHead(ctx, x2, y2, Math.atan2(y2 - y1, x2 - x1), head, color)
    ctx.restore()
}
function guideRing(x, y, color)
{
    ctx.save(); ctx.strokeStyle = color; ctx.shadowColor = color
    ctx.lineWidth = 2.2; ctx.shadowBlur = 14
    ctx.beginPath(); ctx.arc(x, y, 9, 0, 2 * Math.PI); ctx.stroke()
    ctx.globalAlpha = .45; ctx.lineWidth = GUIDE_LAYOUT.ringW
    ctx.beginPath(); ctx.arc(x, y, GUIDE_LAYOUT.ringR, 0, 2 * Math.PI); ctx.stroke()
    ctx.restore()
}
