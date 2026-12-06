// Cached page background for the "61 Noir" style: navy gradient, soft exposure
// blotches, engineering grid, vignette and static film grain. Built once into an
// offscreen canvas at the main canvas' backing resolution by buildBackground() (again
// only when that backing size changes), then blitted 1:1 every frame by draw().
// Purely visual: no gameplay values.
let bgCanvas = null, bgKey = ''   // bgKey: VIEW.key the layer was built for
window.bgBuildCount = 0
function bgRng(seed)
{
    return function() { return (seed = (seed * 16807) % 2147483647) / 2147483647 }
}
function buildBackground()
{
    let W = GAME_W, H = GAME_H
    if (!bgCanvas)
        bgCanvas = document.createElement('canvas')
    bgCanvas.width = canvas.width
    bgCanvas.height = canvas.height
    let g = bgCanvas.getContext('2d')
    // paint in logical GAME_W x GAME_H units at backing resolution
    g.setTransform(VIEW.k, 0, 0, VIEW.k, VIEW.ox, VIEW.oy)
    bgKey = VIEW.key
    let R = bgRng(6161)
    // TASK-336: the whole window in logical units (the field is 0..W x 0..H inside it)
    let win = bgWindowRect(), X0 = win.x, Y0 = win.y, WW = win.w, WH = win.h
    let margins = VIEW.ox > 0 || VIEW.oy > 0

    // diagonal navy gradient (field diagonal, clamped beyond it) + ~40 soft radial exposure blotches (seeded)
    let grad = g.createLinearGradient(0, 0, W, H)
    grad.addColorStop(0, THEME.bg[0])
    grad.addColorStop(0.5, THEME.bg[1])
    grad.addColorStop(1, THEME.bg[2])
    g.fillStyle = grad
    g.fillRect(X0, Y0, WW, WH)
    let blot = function(R, x, y)
    {
        let r = 80 + R() * 300
        let rg = g.createRadialGradient(x, y, 0, x, y, r)
        rg.addColorStop(0, R() < 0.6 ? THEME.blot[0] : THEME.blot[1])
        rg.addColorStop(1, 'rgba(0,0,0,0)')
        g.fillStyle = rg
        g.fillRect(x - r, y - r, 2 * r, 2 * r)
    }
    for (let i = 0; i < 40; i++)
        blot(R, R() * W, R() * H)
    if (margins)
    {
        // the same density of blotches in the margins (own seed: the field's 40 stay put)
        let MR = bgRng(3361), n = Math.round(40 * (WW * WH - W * H) / (W * H))
        for (let i = 0, tries = 0; i < n && tries < 50 * n; tries++)
        {
            let x = X0 + MR() * WW, y = Y0 + MR() * WH
            if (x >= 0 && x <= W && y >= 0 && y <= H)
                continue
            blot(MR, x, y)
            i++
        }
    }

    // engineering grid: 16px minor / 80px major, x 40..W-30, y 30..H-30 (no header)
    let GX0 = 40, GX1 = W - 30, GY0 = 30, GY1 = H - 30
    g.lineWidth = 1
    let grids = [[16, THEME.grid.minor], [80, THEME.grid.major]]
    for (let k = 0; k < grids.length; k++)
    {
        let step = grids[k][0]
        g.strokeStyle = grids[k][1]
        g.beginPath()
        for (let x = 40.5; x <= GX1; x += step)
        {
            g.moveTo(x, GY0)
            g.lineTo(x, GY1)
        }
        for (let y = 30.5; y <= GY1; y += step)
        {
            g.moveTo(GX0, y)
            g.lineTo(GX1, y)
        }
        g.stroke()
    }
    if (margins)
    {
        // TASK-336: the same lattice (same phase: lines at 40.5 + n*step, 30.5 + n*step) continues over
        // the rest of the window; clipped to outside the field grid's rectangle so nothing is drawn twice
        g.save()
        g.beginPath()
        g.rect(X0, Y0, WW, WH)
        g.rect(GX0, GY0, GX1 - GX0, GY1 - GY0)
        g.clip('evenodd')
        for (let k = 0; k < grids.length; k++)
        {
            let step = grids[k][0]
            g.strokeStyle = grids[k][1]
            g.beginPath()
            for (let x = 40.5 + Math.floor((X0 - 40.5) / step) * step; x <= X0 + WW; x += step)
            {
                g.moveTo(x, Y0)
                g.lineTo(x, Y0 + WH)
            }
            for (let y = 30.5 + Math.floor((Y0 - 30.5) / step) * step; y <= Y0 + WH; y += step)
            {
                g.moveTo(X0, y)
                g.lineTo(X0 + WW, y)
            }
            g.stroke()
        }
        g.restore()
    }

    // vignette, centred on the window
    let cx = X0 + WW / 2, cy = Y0 + WH / 2
    let vg = g.createRadialGradient(cx, cy, Math.min(WW, WH) * 0.35, cx, cy, Math.hypot(WW, WH) / 2)
    vg.addColorStop(0, 'rgba(0,4,12,0)')
    vg.addColorStop(1, 'rgba(0,4,12,0.6)')
    g.fillStyle = vg
    g.fillRect(X0, Y0, WW, WH)

    // static film grain: seeded 256px noise tile, overlay-blended once
    let tile = document.createElement('canvas')
    tile.width = tile.height = 256
    let tg = tile.getContext('2d'), img = tg.createImageData(256, 256), TR = bgRng(61)
    for (let i = 0; i < img.data.length; i += 4)
    {
        let v = TR() * 255
        img.data[i] = img.data[i + 1] = img.data[i + 2] = v
        img.data[i + 3] = 255
    }
    tg.putImageData(img, 0, 0)
    g.save()
    g.globalAlpha = 0.07
    g.globalCompositeOperation = 'overlay'
    g.fillStyle = g.createPattern(tile, 'repeat')
    g.fillRect(X0, Y0, WW, WH)
    g.restore()

    window.bgBuildCount++
}
// The whole backing canvas in logical units (VIEW): {x, y, w, h}; equals the field when there are no margins
function bgWindowRect()
{
    let x = -VIEW.ox / VIEW.k, y = -VIEW.oy / VIEW.k
    return {x: x, y: y, w: canvas.width / VIEW.k, h: canvas.height / VIEW.k}
}

function drawIcons()
{
    drawStartIcon()
    if (restartIconVisible())
        drawRestartIcon()
    if (speedIconVisible())
        drawSpeedIcon()
    drawEditIcon()
    drawLinesK()
    menuIcon()
}
// Dashed circle + handwritten 'start' at the level's spawn point; only shown before the level runs.
// TASK-263: the label sits above the circle; below it when the top would leave the field or the box above crosses
// a level line and the one below does not. Its centre is clamped so the (wider Finger Paint) word stays 4 px inside
// the side edges. startLabelPos: {x, y (alphabetic baseline), box [x0, y0, x1, y1]}.
const START_LABEL_FONT = 22
function startLabelPos(x, y)
{
    ctx.save(); ctx.font = START_LABEL_FONT + 'px ' + THEME.fontStack
    const w = ctx.measureText('start').width
    ctx.restore()
    const cx = Math.min(Math.max(x, w / 2 + 4), GAME_W - w / 2 - 4)
    const at = by => ({ x: cx, y: by, box: [cx - w / 2, by - START_LABEL_FONT, cx + w / 2, by + 6] })
    const above = at(y - ball.radius - 12), below = at(y + ball.radius + 12 + START_LABEL_FONT)
    const crosses = p => curLevel().lines.some(l => convexOverlap(boxPoly(p.box), [[l.posX, l.posY], [l.posX2, l.posY2]]))
    if (above.box[1] < 0 || (crosses(above) && !crosses(below) && below.box[3] <= GAME_H))
        return below
    return above
}
function drawStartMarker(x, y)
{
    ctx.save()
    ctx.strokeStyle = THEME.soft; ctx.globalAlpha = .7; ctx.lineWidth = 1.2
    ctx.setLineDash([4, 4])
    ctx.beginPath(); ctx.arc(x, y, ball.radius + 6, 0, Math.PI * 2); ctx.stroke()
    ctx.setLineDash([])
    ctx.globalAlpha = .9; ctx.fillStyle = THEME.soft
    ctx.font = START_LABEL_FONT + 'px ' + THEME.fontStack; ctx.textAlign = 'center'; ctx.textBaseline = 'alphabetic'
    const p = startLabelPos(x, y)
    ctx.fillText('start', p.x, p.y)
    ctx.restore()
}
// TASK-343: the field edge (the ball is lost once it crosses it) marked in level play by sketchy red pencil
// hatching in every margin outside the field (strokes clipped to the margins, 22 logical px apart, alpha 0.35) and a
// wobbly red pencil line along each field side that has a margin. No text. Fixed sketchRng seeds; built once per
// VIEW.key into an offscreen canvas (backing resolution, transparent) and blitted 1:1 by drawMarginHatch().
let hatchCanvas = null, hatchKey = ''   // hatchKey: VIEW.key the layer was built for
window.marginHatchBuildCount = 0
function buildMarginHatch()
{
    hatchKey = VIEW.key
    if (!(VIEW.ox > 0 || VIEW.oy > 0))
        return
    if (!hatchCanvas)
        hatchCanvas = document.createElement('canvas')
    hatchCanvas.width = canvas.width
    hatchCanvas.height = canvas.height
    let g = hatchCanvas.getContext('2d'), RED = THEME.limit
    g.setTransform(VIEW.k, 0, 0, VIEW.k, VIEW.ox, VIEW.oy)
    let win = bgWindowRect(), X0 = win.x, Y0 = win.y, X1 = win.x + win.w, Y1 = win.y + win.h
    let lr = VIEW.ox > 0, tb = VIEW.oy > 0
    // margins: left/right strips full height, top/bottom strips full width
    g.save()
    g.beginPath()
    if (lr)
    {
        g.rect(X0, Y0, -X0, Y1 - Y0)
        g.rect(GAME_W, Y0, X1 - GAME_W, Y1 - Y0)
    }
    if (tb)
    {
        g.rect(X0, Y0, X1 - X0, -Y0)
        g.rect(X0, GAME_H, X1 - X0, Y1 - GAME_H)
    }
    g.clip()
    g.globalAlpha = 0.35
    if (lr)
    {
        let R = sketchRng(11)
        for (let [a, b] of [[X0, 0], [GAME_W, X1]])
            for (let y = Y0 - 120; y < Y1 + 40; y += 22)
                handLine(g, R, a - 10, y + 90, b + 10, y, RED, 1.4, 1, 1.6, 0)
    }
    if (tb)
    {
        // same '/' direction, ~45 degrees across the strip's height
        let R = sketchRng(17)
        for (let [a, b] of [[Y0, 0], [GAME_H, Y1]])
        {
            let d = b - a + 20
            for (let x = X0 - d - 40; x < X1 + 40; x += 22)
                handLine(g, R, x, b + 10, x + d, a - 10, RED, 1.4, 1, 1.6, 0)
        }
    }
    g.restore()
    // wobbly pencil edge along each field side with a margin
    let R2 = sketchRng(3)
    if (lr)
    {
        handLine(g, R2, 0, Y0, 0, Y1, RED, 2.4, 2, 1.2, 0)
        handLine(g, R2, GAME_W, Y0, GAME_W, Y1, RED, 2.4, 2, 1.2, 0)
    }
    if (tb)
    {
        handLine(g, R2, X0, 0, X1, 0, RED, 2.4, 2, 1.2, 0)
        handLine(g, R2, X0, GAME_H, X1, GAME_H, RED, 2.4, 2, 1.2, 0)
    }
    window.marginHatchBuildCount++
}
// Level play only (called by draw() after the route-map / editor returns); nothing at an exact 16:10 window
function drawMarginHatch()
{
    if (hatchKey != VIEW.key)
        buildMarginHatch()
    if (!(VIEW.ox > 0 || VIEW.oy > 0) || !hatchCanvas)
        return
    ctx.save()
    ctx.setTransform(1, 0, 0, 1, 0, 0)
    ctx.drawImage(hatchCanvas, 0, 0)
    ctx.restore()
}
function draw()
{
    if (!bgCanvas || bgKey != VIEW.key)
        buildBackground()
    ctx.setTransform(1, 0, 0, 1, 0, 0)
    ctx.clearRect(0, 0, canvas.width, canvas.height)   // the bg covers the whole canvas (TASK-336); cleared so no frame leaks through AA edges
    ctx.drawImage(bgCanvas, 0, 0)
    applyViewTransform()
    if (drawMap && !editorMode)
    {
        mapDraw() // full-screen route map (js/mapdraw.js)
        return
    }
    if (editorMode)
    {
        editorDraw()
        return
    }
    drawMarginHatch() // TASK-343: red sketch hatch in the margins + pencil field edge (level play only)

    guide()
    drawIcons()


    drawFlag(curLevel().flagX, curLevel().flagY, THEME.ink, THEME.coral)
    drawLines()
    drawAnnotations()
    
    bounce.draw()
    
    if (!levelStarted)
        drawStartMarker(curLevel().ballX, curLevel().ballY)
    drawPortals()
    trailDraw()
    if (!drawPortalBall())
        ball.draw()
    drawNewLine()
    drawSelection() // selected player line: capsule, handles, 'delete' bin
    drawDragHint()  // rejected end drop: short handwritten reason
    drawLockHint()  // edit attempt after a run: "locked after run" hint
    levelCompleted()
}