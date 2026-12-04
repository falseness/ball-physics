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

    // diagonal navy gradient + ~40 soft radial exposure blotches (seeded)
    let grad = g.createLinearGradient(0, 0, W, H)
    grad.addColorStop(0, THEME.bg[0])
    grad.addColorStop(0.5, THEME.bg[1])
    grad.addColorStop(1, THEME.bg[2])
    g.fillStyle = grad
    g.fillRect(0, 0, W, H)
    for (let i = 0; i < 40; i++)
    {
        let x = R() * W, y = R() * H, r = 80 + R() * 300
        let rg = g.createRadialGradient(x, y, 0, x, y, r)
        rg.addColorStop(0, R() < 0.6 ? THEME.blot[0] : THEME.blot[1])
        rg.addColorStop(1, 'rgba(0,0,0,0)')
        g.fillStyle = rg
        g.fillRect(x - r, y - r, 2 * r, 2 * r)
    }

    // engineering grid: 16px minor / 80px major, x 40..W-30, y 30..H-30 (no header)
    g.lineWidth = 1
    let grids = [[16, THEME.grid.minor], [80, THEME.grid.major]]
    for (let k = 0; k < grids.length; k++)
    {
        let step = grids[k][0]
        g.strokeStyle = grids[k][1]
        g.beginPath()
        for (let x = 40.5; x <= W - 30; x += step)
        {
            g.moveTo(x, 30)
            g.lineTo(x, H - 30)
        }
        for (let y = 30.5; y <= H - 30; y += step)
        {
            g.moveTo(40, y)
            g.lineTo(W - 30, y)
        }
        g.stroke()
    }

    // vignette
    let vg = g.createRadialGradient(W / 2, H / 2, Math.min(W, H) * 0.35, W / 2, H / 2, Math.hypot(W, H) / 2)
    vg.addColorStop(0, 'rgba(0,4,12,0)')
    vg.addColorStop(1, 'rgba(0,4,12,0.6)')
    g.fillStyle = vg
    g.fillRect(0, 0, W, H)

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
    g.fillRect(0, 0, W, H)
    g.restore()

    window.bgBuildCount++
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
function draw()
{
    if (!bgCanvas || bgKey != VIEW.key)
        buildBackground()
    ctx.setTransform(1, 0, 0, 1, 0, 0)
    ctx.clearRect(0, 0, canvas.width, canvas.height)   // TASK-335: the margins outside the field are not painted yet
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