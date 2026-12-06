// client (CSS) pixels -> logical GAME_W x GAME_H coordinates (TASK-335: the canvas covers the window,
// the field sits at the backing-px offset VIEW.ox/oy with VIEW.k backing px per logical px)
function clientToLogical(clientX, clientY)
{
    let rect = canvas.getBoundingClientRect()
    let bx = (clientX - rect.left) * canvas.width / rect.width, by = (clientY - rect.top) * canvas.height / rect.height
    return [(bx - VIEW.ox) / VIEW.k, (by - VIEW.oy) / VIEW.k]
}
// logical GAME_W x GAME_H coordinates -> client (CSS) pixels (inverse of clientToLogical)
function logicalToClient(x, y)
{
    let rect = canvas.getBoundingClientRect()
    return [rect.left + (VIEW.ox + x * VIEW.k) * rect.width / canvas.width,
        rect.top + (VIEW.oy + y * VIEW.k) * rect.height / canvas.height]
}
// MouseEvent or Touch (both carry clientX/clientY)
function mouseCoords(event)
{
    return clientToLogical(event.clientX, event.clientY)
}

function collisionTwoCircles(x1, y1, r1, x2, y2, r2)
{
    let d = Math.sqrt(Math.pow(x1 - x2, 2) + Math.pow(y1 - y2, 2))
    if (d < r1 + r2)
        return true
    return false
}
// list defaults to the game's lines (the editor passes its working copy's lines)
function dotСorrection(x, y, r, list = lines)
{
    for (let i = 0; i < list.length; ++i)
    {
        if (collisionTwoCircles(x, y, r, list[i].posX, list[i].posY, list[i].radius))
            return [list[i].posX, list[i].posY]
        if (collisionTwoCircles(x, y, r, list[i].posX2, list[i].posY2, list[i].radius))
            return [list[i].posX2, list[i].posY2]
    }
    return [x, y]
}

// TASK-344: player lines stay inside the field [0,GAME_W]x[0,GAME_H]
function inField(coords)
{
    return coords[0] >= 0 && coords[0] <= GAME_W && coords[1] >= 0 && coords[1] <= GAME_H
}
// the nearest field point (same clamp as select.js dragMove)
function clampToField(coords)
{
    return [Math.max(0, Math.min(GAME_W, coords[0])), Math.max(0, Math.min(GAME_H, coords[1]))]
}

document.addEventListener('mousemove', function(event)
{
    if (line)
    {
        let coords = clampToField(mouseCoords(event))
        line.posX2 = coords[0]
        line.posY2 = coords[1]
    }
})
// Line being drawn: faint construction line running 60px past both ends,
// a firmer 1.6px segment between the actual endpoints and a handwritten (x, y) readout of the cursor end
// l defaults to the in-progress player line (the editor passes its own preview)
const NEWLINE_FONT = 20
function drawNewLine(l = line)
{
    if (!l)
        return
    const x1 = l.posX, y1 = l.posY, x2 = l.posX2, y2 = l.posY2
    const len = Math.hypot(x2 - x1, y2 - y1)
    const a = len > 0 ? Math.atan2(y2 - y1, x2 - x1) : 0, ext = 60
    ctx.save()
    if (len > 0)
    {
        ctx.strokeStyle = THEME.soft; ctx.globalAlpha = .45; ctx.lineWidth = 1
        ctx.beginPath()
        ctx.moveTo(x1 - Math.cos(a) * ext, y1 - Math.sin(a) * ext)
        ctx.lineTo(x2 + Math.cos(a) * ext, y2 + Math.sin(a) * ext)
        ctx.stroke()
        ctx.globalAlpha = 1
        handLine(ctx, sketchRng(sketchSeed([x1, y1, x2, y2])), x1, y1, x2, y2, THEME.ink, 1.6, 1, 0.5, 0)
    }
    ctx.fillStyle = THEME.ink
    ctx.beginPath(); ctx.arc(x1, y1, 2.5, 0, Math.PI * 2); ctx.fill()
    ctx.fillStyle = THEME.soft
    ctx.font = NEWLINE_FONT + 'px ' + THEME.fontStack; ctx.textAlign = 'left'; ctx.textBaseline = 'alphabetic'
    const t = '(' + Math.round(x2) + ', ' + Math.round(y2) + ')', w = ctx.measureText(t).width
    // TASK-263: right of the cursor end, mirrored to its left when the readout would pass the field's right edge;
    // above the cursor when it would pass the bottom edge
    const tx = x2 + 14 + w > GAME_W - 4 ? x2 - 14 - w : x2 + 14, ty = y2 + 34 > GAME_H - 6 ? y2 - 16 : y2 + 34
    ctx.fillText(t, Math.max(4, tx), ty)
    ctx.restore()
}