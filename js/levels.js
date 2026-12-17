let levels = []

levels.push(
{
    // Same start as before (512, 125): levels.js used to run while the canvas still had its
    // 1024x750 HTML size, so half the width and half the height minus 250 gave these values.
    ballX: GAME_W * 0.4,
    ballY: GAME_H / 2 - 275,
    flagX: 200,
    flagY: 450,
    flagRotate: 0,
    lineK: 1,
    lines: [
        new Line(100, 450, 300, 450, dotRadius, levelLineColor, 'line'), 
        new Line(100, 450, 100, 200, dotRadius, levelLineColor, 'line')],
    unlock: 1
}, 
{
    
    ballX: 100,
    ballY: 15,
    flagX: 360,
    flagY: 400,
    flagRotate: 0,
    lineK: 1,
    lines: [
        new Line(0, 50, 200, 250, dotRadius, levelLineColor, 'line'),
        new Line(235, 235, 420, 50, dotRadius, levelLineColor, 'line'),
        new Line(450, 400, 280, 400, dotRadius, levelLineColor, 'line')
    ],
    unlock: 0
},
{
    ballX: 200,
    ballY: 150,
    flagX: 390,
    flagY: 340,
    flagRotate: -0.96667 + Math.PI * 1.5,
    lineK: 2,
    lines: [
        new Line(100, 400, 300, 400, dotRadius, levelLineColor, 'line'),
        new Line(300, 400, 450, 300, dotRadius, levelLineColor, 'line')],
    unlock: 0
},
{
    ballX: 200,
    ballY: 50,
    flagX: 300,
    flagY: 281,
    flagRotate: Math.PI,
    lineK: 2,
    lines: [
        new Line(250, 0, 250, 60, dotRadius, levelLineColor, 'line'),
        new Line(250, 60, 170, 70, dotRadius, levelLineColor, 'line'),
        new Line(0, 280, 450, 280, dotRadius, levelLineColor, 'line')
    ],
    unlock: 0
},
{
    ballX: 645,
    ballY: 50,
    flagX: 430,
    flagY: 100,
    flagRotate: Math.PI / 2,
    lineK: 1,
    lines: [
        new Line(240, 370, 80, 250, dotRadius, levelLineColor, 'line'),
        new Line(430, 250, 430, 10, dotRadius, levelLineColor, 'line'),
        new Line(430, 310, 430, 600, dotRadius, levelLineColor, 'line')
    ],
    unlock: 0
},
{
    ballX: 200,
    ballY: 50,
    flagX: 360,
    flagY: 400,
    flagRotate: 0,
    lineK: 3,
    lines: [
        new Line(0, 280, 450, 280, dotRadius, levelLineColor, 'line'),
        new Line(450, 280, 450, 400, dotRadius, levelLineColor, 'line'),
        new Line(450, 400, 280, 400, dotRadius, levelLineColor, 'line')
    ],
    unlock: 0
},
null, // srcId 7: removed (TASK-308)
null, // srcId 8: removed (TASK-247)
{
    ballX: 40,
    ballY: 15,
    flagX: 370,
    flagY: 600,
    flagRotate: 0,
    lineK: 1,
    lines: [
        new Line(350, 260, 0, 0, dotRadius, levelLineColor, 'line'),
        new Line(380, 180, 380, 300, dotRadius, levelLineColor, 'line'),
        new Line(380, 300, 630, 450, dotRadius, levelLineColor, 'line'),
        new Line(800, 700, 1000, 500, dotRadius, levelLineColor, 'line'),
        new Line(340, 600, 390, 600, dotRadius, levelLineColor, 'line'),
        new Line(380, 300, 340, 600, dotRadius, levelLineColor, 'line'),
        new Line(630, 520, 630, 250, dotRadius, levelLineColor, 'line'),
        new Line(630, 650, 630, 550, dotRadius, levelLineColor, 'line')
    ],
    unlock: 0
},
{
    ballX: 40,
    ballY: 15,
    flagX: 240,
    flagY: 150,
    flagRotate: 0,
    lineK: 2,
    lines: [
        new Line(100, 10, 100, 300, dotRadius, levelLineColor, 'line'),
        new Line(100, 300, 300, 300, dotRadius, levelLineColor, 'line'),
        new Line(300, 200, 200, 200, dotRadius, levelLineColor, 'line'),
        new Line(200, 200, 200, 150, dotRadius, levelLineColor, 'line'),
        new Line(200, 150, 300, 150, dotRadius, levelLineColor, 'line'),
        new Line(300, 200, 300, 10, dotRadius, levelLineColor, 'line')
    ],
    unlock: 0
},
null, // srcId 11: removed (TASK-247)
{
    // Level 12, 'understanding portals' (the user's editor export, squared): the ball drops onto
    // portal B (pad y = 510, front facing up) right under it and comes out of portal A (pad
    // y = 310, front facing up) moving up. The flag hangs under the ceiling in the top-left corner.
    // Pad A was at y = 695 in the export; TASK-073 raised it to 310 so the B -> A exit can reach the
    // flag (a teleport keeps the speed, so the ball rises only ~155 px above A; one deflector line wins).
    ballX: 195,
    ballY: 355,
    flagX: 47,
    flagY: 161,
    flagRotate: -Math.PI / 2,
    lineK: 1,
    lines: [
        new Line(43, 112, 453, 112, dotRadius, levelLineColor, 'line'),
        new Line(43, 112, 43, 209, dotRadius, levelLineColor, 'line'),
        new Line(289, 310, 449, 310, dotRadius, levelLineColor, 'line'),
        new Line(86, 510, 246, 510, dotRadius, levelLineColor, 'line')
    ],
    // wall portals {line, u, side, h, name} (see portalResolve): A at (369, 310) facing up (0, -1),
    // B at (166, 510) facing up (0, -1)
    portals: [
        { line: 2, u: 0.5, side: -1, h: 45, name: 'A' },
        { line: 3, u: 0.5, side: -1, h: 45, name: 'B' }
    ],
    unlock: 0
},
{
    // Level 13, 'accelerator': a closed box with a shelf in the middle. Portal A is cut into the
    // floor (front facing up), portal B into the shelf's underside (front facing down), so a ball
    // falling into A drops out of B above it and gains speed on every loop.
    ballX: 430,
    ballY: 655,
    flagX: 362,
    flagY: 112,
    flagRotate: -Math.PI / 2,
    lineK: 2,
    lines: [
        new Line(360, 755, 1240, 755, dotRadius, levelLineColor, 'line'),
        new Line(1240, 755, 1240, 70, dotRadius, levelLineColor, 'line'),
        new Line(360, 755, 360, 70, dotRadius, levelLineColor, 'line'),
        new Line(360, 70, 1240, 70, dotRadius, levelLineColor, 'line'),
        new Line(694, 377, 894, 377, dotRadius, levelLineColor, 'line')
    ],
    // wall portals {line, u, side, h, name} (see portalResolve): A at (790, 755) facing up (0, -1),
    // B at (794, 377) on the shelf's underside facing down (0, 1)
    portals: [
        { line: 0, u: (790 - 360) / 880, side: -1, h: 45, name: 'A' },
        { line: 4, u: 0.5, side: 1, h: 45, name: 'B' }
    ],
    unlock: 0
},
null, // srcId 14: removed (TASK-247)
{
    // Level 15 (source: artifacts/new_level15.json, the user's editor export, numbers kept verbatim):
    // a tall wall with portal A on its right face, a corner around the flag next to the wall top, and
    // portal B on a floor pad at the bottom left, facing up.
    ballX: 499.690965229397,
    ballY: 197.81974248927037,
    flagX: 637.5743052452814,
    flagY: 168.90987124463518,
    flagRotate: 4.71238898038469,
    lineK: 1,
    lines: [
        new Line(633, 90, 633, 791, dotRadius, levelLineColor, 'line'),
        new Line(1239, 623.0504101869152, 1239, 30, dotRadius, levelLineColor, 'line'),
        new Line(1239, 30, 999, 30, dotRadius, levelLineColor, 'line'),
        new Line(60.01501619660557, 667.9957087306927, 225.98710429701066, 667.9957087306927, dotRadius, levelLineColor, 'line')
    ],
    // wall portals {line, u, side, h, name} (see portalResolve): A on the wall at x 633 facing right (1, 0),
    // B on the floor pad facing up (0, -1)
    portals: [
        { line: 0, u: 0.30527817403708984, side: -1, h: 45, name: 'A' },
        { line: 3, u: 0.4761173752350055, side: -1, h: 45, name: 'B' }
    ],
    unlock: 0
},
{
    // Level 16 (the user's editor export 'level (2)', squared; both free-standing portals got their own
    // 160 px pads): portal A on a floor pad facing up, portal B on a short wall at the bottom left
    // facing right, a ledge under the flag and a sloped ramp on the right.
    ballX: 291,
    ballY: 255,
    flagX: 1035,
    flagY: 114,
    flagRotate: Math.PI,
    lineK: 1,
    lines: [
        new Line(43, 750, 165, 750, dotRadius, levelLineColor, 'line'),
        new Line(312, 244, 312, 475, dotRadius, levelLineColor, 'line'),
        new Line(920, 110, 1137, 110, dotRadius, levelLineColor, 'line'),
        new Line(1233, 670, 829, 778, dotRadius, levelLineColor, 'line'),
        new Line(437, 469, 597, 469, dotRadius, levelLineColor, 'line'),
        new Line(64, 590, 64, 750, dotRadius, levelLineColor, 'line')
    ],
    // wall portals {line, u, side, h, name} (see portalResolve): A at (517, 469) on the pad facing up (0, -1),
    // B at (64, 689) facing right (1, 0)
    portals: [
        { line: 4, u: 0.5, side: -1, h: 45, name: 'A' },
        { line: 5, u: (689 - 590) / 160, side: -1, h: 45, name: 'B' }
    ],
    unlock: 0
},
{
    // Level 17 (the user's editor export 'level (3)', squared; portal A snapped onto its wall, the
    // free-standing B portal got its own 160 px pad): the flag sits in a pocket on the right, behind
    // the wall that carries portal A on its left face; B is on a floor pad at the left.
    ballX: 519,
    ballY: 317,
    flagX: 1239,
    flagY: 645,
    flagRotate: Math.PI / 2,
    lineK: 1,
    lines: [
        new Line(308, 253, 308, 475, dotRadius, levelLineColor, 'line'),
        new Line(1091, 749, 1091, 245, dotRadius, levelLineColor, 'line'),
        new Line(1242, 34, 1242, 748, dotRadius, levelLineColor, 'line'),
        new Line(1091, 697, 1242, 697, dotRadius, levelLineColor, 'line'),
        new Line(1242, 34, 996, 34, dotRadius, levelLineColor, 'line'),
        new Line(38, 342, 198, 342, dotRadius, levelLineColor, 'line')
    ],
    // wall portals {line, u, side, h, name} (see portalResolve): A at (1091, 561) facing left (-1, 0),
    // B at (118, 342) on the pad facing up (0, -1)
    portals: [
        { line: 1, u: (749 - 561) / 504, side: -1, h: 45, name: 'A' },
        { line: 5, u: 0.5, side: -1, h: 45, name: 'B' }
    ],
    unlock: 0
},
{
    // Level 18, 'send it back' (TASK-129, lineK 2): a full-height wall x = 640 (y 0 to 800) shuts the ball's chamber off
    // from the flag pit (floor y = 700 between x 640 and 1000). Portal A is cut into the wall's left face
    // (facing left), portal B into the right face of the short pit wall x = 1000 (facing right), so B fires
    // the ball AWAY from the pit. One line feeds A, a second, steep line on the right must turn the exit
    // stream back up and over the pit wall onto the flag (the two lines need opposite slopes).
    ballX: 220,
    ballY: 140,
    flagX: 820,
    flagY: 700,
    flagRotate: 0,
    lineK: 2,
    lines: [
        new Line(640, 0, 640, 800, dotRadius, levelLineColor, 'line'),
        new Line(640, 700, 1000, 700, dotRadius, levelLineColor, 'line'),
        new Line(1000, 450, 1000, 700, dotRadius, levelLineColor, 'line')
    ],
    // wall portals {line, u, side, h, name} (see portalResolve): A at (640, 560) facing left (-1, 0),
    // B at (1000, 620) facing right (1, 0)
    portals: [
        { line: 0, u: 0.7, side: 1, h: 45, name: 'A' },
        { line: 2, u: 0.68, side: -1, h: 45, name: 'B' }
    ],
    unlock: 0
},
{
    // Level 19, 'kick it up' (TASK-131, lineK 2): portal A is cut into the UNDERSIDE of the middle shelf y = 450
    // (facing down), so the ball can only enter it moving up. The ball starts above the short right floor y = 300 and
    // the flag sits on a high shelf (y = 170) above the ball's start, out of reach without the portal. One line rolls
    // the ball off the floor's left end (it drops under the middle shelf), a second line below the shelf kicks it up
    // into A; B, high on the left wall x = 40 facing right, fires it up and over onto the flag shelf.
    ballX: 900,
    ballY: 250,
    flagX: 420,
    flagY: 170,
    flagRotate: 0,
    lineK: 2,
    lines: [
        new Line(700, 300, 1000, 300, dotRadius, levelLineColor, 'line'),
        new Line(250, 450, 550, 450, dotRadius, levelLineColor, 'line'),
        new Line(40, 400, 40, 60, dotRadius, levelLineColor, 'line'),
        new Line(300, 170, 500, 170, dotRadius, levelLineColor, 'line')
    ],
    // wall portals {line, u, side, h, name} (see portalResolve): A at (400, 450) on the middle shelf's underside
    // facing down (0, 1), B at (40, 200) facing right (1, 0)
    portals: [
        { line: 1, u: 0.5, side: 1, h: 45, name: 'A' },
        { line: 2, u: 200 / 340, side: 1, h: 45, name: 'B' }
    ],
    unlock: 0
},
{
    // Level 20, 'through the window twice' (TASK-133, lineK 3): a divider floor y = 420 splits the field; its only
    // opening is the window x 480..800. The ball starts on the upper-left part (it bounces in place there until a
    // line moves it; the lip x = 40 stops it rolling off the left end). The flag hangs under a shelf y = 180 right
    // above the window, 200 px higher than the ball's start, so only a teleported ball can reach it. Portal A is on
    // a floor pad at the bottom left (facing up), portal B low on the right wall x = 1240 (facing left), 250 px
    // above A. One line rolls the ball down through the window, a second line under the window feeds A, and B's
    // leftward exit stream needs a third line that turns it back up through the same window onto the flag.
    ballX: 300,
    ballY: 380,
    flagX: 660,
    flagY: 180,
    flagRotate: Math.PI,
    lineK: 3,
    lines: [
        new Line(40, 420, 480, 420, dotRadius, levelLineColor, 'line'),
        new Line(800, 420, 1240, 420, dotRadius, levelLineColor, 'line'),
        new Line(560, 180, 760, 180, dotRadius, levelLineColor, 'line'),
        new Line(120, 770, 280, 770, dotRadius, levelLineColor, 'line'),
        new Line(1240, 760, 1240, 440, dotRadius, levelLineColor, 'line'),
        new Line(40, 360, 40, 420, dotRadius, levelLineColor, 'line')
    ],
    // wall portals {line, u, side, h, name} (see portalResolve): A at (200, 770) on the bottom pad facing up (0, -1),
    // B at (1240, 520) on the right wall facing left (-1, 0)
    portals: [
        { line: 3, u: 0.5, side: -1, h: 45, name: 'A' },
        { line: 4, u: 0.75, side: -1, h: 45, name: 'B' }
    ],
    unlock: 0
},
{
    // Level 21, 'bank shot' (TASK-135, lineK 2): portal A is cut into a 45-degree slope (x 480..680, rising to the right)
    // facing up-left, the first portal on a slanted line. A teleport turns the velocity by the angle between the two
    // portal fronts, so the direction the ball enters A decides where it leaves B (a floor pad on the left facing up,
    // 400 px higher than A and above the ball's start, so the ball can never drop into B): only a ball entering A
    // head-on (moving down-right) leaves B straight up into the flag that hangs under the ceiling right above B. The ball starts on a pad up and to the RIGHT of A (it bounces in place
    // there until a line moves it), so it can only fall onto A from the right, which sends it out of B to the right.
    // One line rolls it off the pad to the left, a second, steep line under that bank-shots it back down-right into A.
    ballX: 900,
    ballY: 300,
    flagX: 220,
    flagY: 80,
    flagRotate: Math.PI,
    lineK: 2,
    lines: [
        new Line(820, 320, 980, 320, dotRadius, levelLineColor, 'line'),
        new Line(480, 760, 680, 560, dotRadius, levelLineColor, 'line'),
        new Line(140, 260, 300, 260, dotRadius, levelLineColor, 'line'),
        new Line(140, 80, 300, 80, dotRadius, levelLineColor, 'line')
    ],
    // wall portals {line, u, side, h, name} (see portalResolve): A at (580, 660) on the slope facing up-left
    // (-0.71, -0.71), B at (220, 260) on the pad facing up (0, -1)
    portals: [
        { line: 1, u: 0.5, side: -1, h: 45, name: 'A' },
        { line: 2, u: 0.5, side: -1, h: 45, name: 'B' }
    ],
    unlock: 0
},
{
    // Level 22, 'two laps' (TASK-137, lineK 3): portal A is on a small floor pad at the bottom (facing up), portal B
    // on the right wall (facing left) 200 px higher. A ball that falls into A comes out of B higher than it went in,
    // so every A->B lap adds that height to its energy. The flag hangs under a ceiling in the top-left corner, shielded
    // on the right by a wall x = 340 down to y = 300; it is 300 px above the ball's start (the ball bounces in place
    // on its pad until a line moves it), more than one lap can give. One line rolls the ball off its pad into A, a
    // second line under B's exit stream turns it back into A for the second lap, and the faster ball then needs a
    // third line to reach the shielded flag. A sloped roof over the start pad keeps the pad from doing line 3's job.
    ballX: 180,
    ballY: 400,
    flagX: 200,
    flagY: 100,
    flagRotate: Math.PI,
    lineK: 3,
    lines: [
        new Line(100, 420, 260, 420, dotRadius, levelLineColor, 'line'),
        new Line(480, 760, 620, 760, dotRadius, levelLineColor, 'line'),
        new Line(1240, 720, 1240, 400, dotRadius, levelLineColor, 'line'),
        new Line(120, 100, 280, 100, dotRadius, levelLineColor, 'line'),
        new Line(340, 40, 340, 300, dotRadius, levelLineColor, 'line'),
        // sloped roof over the start pad (TASK-138): a ball bouncing on the pad (or falling onto it) cannot rise
        // straight into the flag above, and the slope keeps the roof itself from becoming a launch pad
        new Line(60, 390, 260, 340, dotRadius, levelLineColor, 'line')
    ],
    // wall portals {line, u, side, h, name} (see portalResolve): A at (550, 760) on the bottom pad facing up (0, -1),
    // B at (1240, 560) on the right wall facing left (-1, 0)
    portals: [
        { line: 1, u: 0.5, side: -1, h: 45, name: 'A' },
        { line: 2, u: 0.5, side: -1, h: 45, name: 'B' }
    ],
    unlock: 0
},
{
    // Level 23, 'wrong way in' (TASK-141, lineK 2): the ball starts on a slope and rolls off it by itself, straight
    // into floor portal B (facing up) in the long floor below. That is the trap: going in through B drops the ball
    // out of A, which is on a low wall under the floor (facing right) 215 px lower than B, so it loses that height
    // and flies off to the right; it can never come back up to the flag. The flag hangs under a ceiling high above
    // B, higher than the ball's start, so only an A -> B teleport (which gains the 215 px) can reach it. One line
    // has to make the ball jump over B (a bridge over B would also block B's exit stream), and a second line under
    // the floor's open right end has to send the falling ball back left into A, so that it comes out of B going up.
    ballX: 110,
    ballY: 238,
    flagX: 500,
    flagY: 50,
    flagRotate: Math.PI,
    lineK: 2,
    lines: [
        new Line(60, 240, 330, 330, dotRadius, levelLineColor, 'line'),
        new Line(40, 520, 760, 520, dotRadius, levelLineColor, 'line'),
        new Line(600, 600, 600, 800, dotRadius, levelLineColor, 'line'),
        new Line(420, 50, 580, 50, dotRadius, levelLineColor, 'line'),
        new Line(60, 180, 60, 240, dotRadius, levelLineColor, 'line')
    ],
    // wall portals {line, u, side, h, name} (see portalResolve): A at (600, 735) on the low wall facing right (1, 0),
    // B at (555, 520) on the floor facing up (0, -1)
    portals: [
        { line: 2, u: 0.675, side: -1, h: 45, name: 'A' },
        { line: 1, u: 0.715, side: -1, h: 45, name: 'B' }
    ],
    unlock: 0
},
{
    // Level 24, 'pick the half' (TASK-143, lineK 2 since TASK-329): a teleport keeps the ball's offset along the opening but
    // mirrors it (a ball touching A at s along A's opening leaves B at -s), so WHERE the ball goes into A decides
    // where it comes out of B. B is on the left wall x = 60 (facing right), and a long shelf y = 360 starts right at
    // B's centre and splits B's mouth into two lanes: the upper lane leads above the shelf to the flag, the lower
    // lane into a tunnel (shelf + floor y = 410) that throws the ball off the right edge of the field. A is on a
    // floor pad at the bottom (facing up), 400 px lower than B. The ball starts on a pad to the left of A (it bounces
    // in place there until a line moves it); rolled off its pad it drops onto A's LEFT half, which is the tunnel
    // lane. A's right half (the upper lane) is under a small roof, so it can only be reached from the right: one line
    // carries the ball past A, a second banks it back left under the roof into A's right half; the flag is in a
    // pocket under the ceiling that is open only to the right. The TASK-143 design used a third line to send the
    // ball back left; TASK-333's 2-line win (shoot.py LEVEL24_LINES, from a real player's) does it with teleports.
    // TASK-251: the roof (line 6) now hangs from just above A's centre down to the right, (478,630)-(560,690). Before,
    // a ball merely tipped off the pad fell onto A's centre (blocked: the exit would overlap the shelf), bounced up
    // against the flat roof and dropped back into A's right half, so the level was won without the speed panel
    // (the long flat line 1). Now that bounce is thrown left, and A's right half is reached only from the right.
    ballX: 260,
    ballY: 470,
    flagX: 820,
    flagY: 110,
    flagRotate: Math.PI,
    lineK: 2,
    lines: [
        new Line(60, 200, 60, 520, dotRadius, levelLineColor, 'line'),
        new Line(60, 360, 1240, 360, dotRadius, levelLineColor, 'line'),
        new Line(60, 410, 1240, 410, dotRadius, levelLineColor, 'line'),
        new Line(400, 760, 560, 760, dotRadius, levelLineColor, 'line'),
        new Line(180, 490, 340, 490, dotRadius, levelLineColor, 'line'),
        new Line(700, 110, 900, 110, dotRadius, levelLineColor, 'line'),
        new Line(478, 630, 560, 690, dotRadius, levelLineColor, 'line'),
        new Line(700, 110, 700, 260, dotRadius, levelLineColor, 'line'),
        new Line(700, 260, 900, 260, dotRadius, levelLineColor, 'line')
    ],
    // wall portals {line, u, side, h, name} (see portalResolve): A at (480, 760) on the bottom pad facing up (0, -1),
    // B at (60, 360) on the left wall facing right (1, 0), right where the shelf (line 1) meets the wall
    portals: [
        { line: 3, u: 0.5, side: -1, h: 45, name: 'A' },
        { line: 0, u: 0.5, side: -1, h: 45, name: 'B' }
    ],
    unlock: 0
},
null, // srcId 25: removed (TASK-299)
{
    // Level 26, 'one line, two jobs' (TASK-147, lineK 4): the ball bounces in place on a pad in the top-left
    // corner, under the flag's pocket (a ceiling, a wall x = 240 on the right and the pad as the floor, open only
    // to the left). Portal A lies in the floor of a shaft at the bottom (facing up), portal B on a short wall
    // on the right (facing left), 360 px higher, so only an A -> B teleport gives the ball the height the flag
    // needs. The trip has five jobs and the player has four lines: (1) tip the ball off the pad to the left,
    // (2) a long ramp under the pad's open side that carries the falling ball right to the shaft, (3) a
    // backboard right of the shaft (TASK-148: the shaft has a roof and only a side window on its right, above
    // a short right wall, so a ball arcing in from the left cannot drop into A; it must be bounced back; the
    // roof slants up to the right, so a ball that enters B from the left and leaves A upwards is deflected out
    // of the window instead of falling back into A, i.e. B is no shortcut around the backboard), (4) a
    // lift for B's almost flat exit stream, which flies back left over the field and would fall off its left
    // edge, and (5) a reflector at the left edge that turns the rising ball right into the pocket. B's stream
    // comes back over the ramp of job 2 in the opposite direction, so the same line can do job 4: a ball that
    // lands on it going left bounces up-left steeply. One line has to work on both sides of the teleport.
    ballX: 170,
    ballY: 280,
    flagX: 175,
    flagY: 130,
    flagRotate: Math.PI,
    lineK: 4,
    lines: [
        new Line(100, 300, 240, 300, dotRadius, levelLineColor, 'line'),
        new Line(240, 130, 240, 300, dotRadius, levelLineColor, 'line'),
        new Line(60, 130, 260, 130, dotRadius, levelLineColor, 'line'),
        new Line(690, 760, 810, 760, dotRadius, levelLineColor, 'line'),
        new Line(1060, 340, 1060, 460, dotRadius, levelLineColor, 'line'),
        new Line(690, 640, 690, 760, dotRadius, levelLineColor, 'line'),
        new Line(810, 720, 810, 760, dotRadius, levelLineColor, 'line'),
        new Line(690, 640, 810, 580, dotRadius, levelLineColor, 'line')
    ],
    // wall portals {line, u, side, h, name} (see portalResolve): A at (750, 760) in the shaft floor facing up
    // (0, -1), B at (1060, 400) on the short right wall facing left (-1, 0)
    portals: [
        { line: 3, u: 0.5, side: -1, h: 45, name: 'A' },
        { line: 4, u: 0.5, side: 1, h: 45, name: 'B' }
    ],
    unlock: 0
},
null, // srcId 27: removed (TASK-247)
null, // srcId 28: removed (TASK-299)
null, // srcId 29: removed (TASK-247)
null, // srcId 30: removed (TASK-299)
{
    // Level 31, 'low door' (TASK-157; lineK 3 since TASK-328): portal A is a tall door (h 120, y 520..760) facing right in the
    // divider wall x = 600, and a thick porch slab (y 680..700) splits it into an upper and a lower part. A
    // teleport keeps the ball's speed, and the ball is faster the lower it goes into the door, so the entry height
    // is an energy dial: B (a small floor portal facing up, far left, under a roof) throws a ball from the upper part
    // only to an energy level of y >= 240, one from the lower part to y 146..200. The flag hangs in a bell under the
    // top edge that is open only at the bottom, and it needs y <= ~219. The ball bounces in place on a pad at the top
    // right; the known 3-line solution (a real player's, TASK-331/332) is one long ramp from the pad down towards
    // door A, then two lines on the left that take the ball from B up into the bell (win via A->B; see
    // tests/visual/shoot.py LEVEL31_LINES).
    ballX: 1180,
    ballY: 300,
    flagX: 520,
    flagY: 110,
    flagRotate: Math.PI,
    lineK: 3,
    lines: [
        new Line(1120, 440, 1240, 440, dotRadius, levelLineColor, 'line'),
        new Line(600, 780, 680, 780, dotRadius, levelLineColor, 'line'),
        new Line(600, 680, 680, 680, dotRadius, levelLineColor, 'line'),
        new Line(600, 700, 680, 700, dotRadius, levelLineColor, 'line'),
        new Line(680, 680, 680, 700, dotRadius, levelLineColor, 'line'),
        new Line(600, 240, 600, 780, dotRadius, levelLineColor, 'line'),
        new Line(100, 620, 220, 620, dotRadius, levelLineColor, 'line'),
        new Line(60, 470, 260, 470, dotRadius, levelLineColor, 'line'),
        new Line(260, 470, 260, 560, dotRadius, levelLineColor, 'line'),
        new Line(440, 110, 600, 110, dotRadius, levelLineColor, 'line'),
        new Line(440, 110, 440, 220, dotRadius, levelLineColor, 'line'),
        new Line(600, 110, 600, 220, dotRadius, levelLineColor, 'line')
    ],
    // wall portals {line, u, side, h, name} (see portalResolve): A at (600, 640) on the divider wall facing right
    // (1, 0), h 120; B at (160, 620) in the small floor plate facing up (0, -1), h 45
    portals: [
        { line: 5, u: 0.740741, side: -1, h: 120, name: 'A' },
        { line: 6, u: 0.5, side: -1, h: 45, name: 'B' }
    ],
    unlock: 0
},
null, // srcId 32: removed (TASK-299)
{
    // Level 33, 'portal off' (TASK-350, lineK 2): the ball starts sitting on portal A, which is cut into a ramp
    // (x 80..400, sloping down to the right, facing up-right), 0.2 px short of touching its opening, so pressing play
    // drops it straight through A; B, low on a short wall near the left edge (facing left), lets it out with no speed
    // at y ~695, far below the flag, where it falls off the bottom of the field (the trap: it can never climb back).
    // No usable player line fits between the ball and A (a line within the ball radius of the ball is refused, which
    // leaves a 0.2 px gap). The only way is to switch
    // the pair off: a player line laid next to B's opening makes every exit there overlap that line, so A refuses the
    // ball (the exit-overlap block, TASK-172) and it bounces off A as off a solid ramp, rolls down and flies off the
    // ramp's end. A second line bounces it up into the flag's bell (a roof with two walls, open at the bottom) on the
    // right (tests/visual/shoot.py LEVEL33_LINES; tools/route_check.py pred33: a blocked entry at A, no teleport).
    ballX: 243.51,
    ballY: 300.27,
    flagX: 1000,
    flagY: 300,
    flagRotate: Math.PI,
    lineK: 2,
    lines: [
        new Line(80, 220, 400, 400, dotRadius, levelLineColor, 'line'),
        new Line(30, 560, 30, 760, dotRadius, levelLineColor, 'line'),
        new Line(930, 300, 1070, 300, dotRadius, levelLineColor, 'line'),
        new Line(930, 300, 930, 420, dotRadius, levelLineColor, 'line'),
        new Line(1070, 300, 1070, 420, dotRadius, levelLineColor, 'line')
    ],
    // wall portals {line, u, side, h, name} (see portalResolve): A at (208, 292) on the ramp facing up-right
    // (0.49, -0.87); the ball sits 10.2 px in front of A's opening, 35 px down the ramp from A's centre (a start
    // already inside the touch range, < 10 px, made the first refused bounce push the ball out of the plane: an
    // energy gain, invariants I3; on A's upper half the 'start' label hit the 'portal A' label, font_fit); B at
    // (30, 660) on the short wall facing left (-1, 0)
    portals: [
        { line: 0, u: 0.4, side: -1, h: 45, name: 'A' },
        { line: 1, u: 0.5, side: 1, h: 45, name: 'B' }
    ],
    unlock: 0
},
{
    // Level 34, 'chimney' (TASK-352, lineK 3): the ball bounces in place on a small pad inside a closed box at the top
    // right (a slot with a ceiling, walls x 840/960, and portal A as its floor at y 470, facing up). A player line tips
    // it off the pad and it falls into A. B, high on a short wall at x 200 under the shaft's ceiling (facing left),
    // throws it out fast (~18 px/frame) and almost level to the left, over a 200 px wide shaft that has no walls of its
    // own: the field's left edge on one side, open space under B's wall on the other. The flag stands at the bottom, deep
    // in a low pocket in the bottom-left corner (a roof y 650 over x 0..110, a back wall on the field's edge, open to the
    // right), so the ball has to come down the shaft and in from the right under the roof. Two player walls make the
    // shaft (one along the left edge down to the pocket's roof, one from the end of B's wall down to the floor): the ball
    // bounces back and forth between them all the way down and into the pocket. The shaft's floor right of the pocket
    // slopes down to the right (x 110..200), so a ball dropped straight down the shaft (one mirror line in B's stream)
    // is kicked away from the pocket, not into it (TASK-352 iterations.md, attempt 3). The shaft's ceiling and the
    // closed box keep every teleport's extra energy inside (tests/visual/shoot.py LEVEL34_LINES; tools/route_check.py
    // pred34: >= 4 alternating bounce runs on the same two player lines, >= 150 px down).
    ballX: 900,
    ballY: 120,
    flagX: 30,
    flagY: 790,
    flagRotate: 0,
    lineK: 3,
    lines: [
        new Line(840, 470, 960, 470, dotRadius, levelLineColor, 'line'),
        new Line(200, 20, 200, 260, dotRadius, levelLineColor, 'line'),
        new Line(880, 200, 920, 200, dotRadius, levelLineColor, 'line'),
        new Line(840, 60, 840, 470, dotRadius, levelLineColor, 'line'),
        new Line(960, 60, 960, 470, dotRadius, levelLineColor, 'line'),
        new Line(0, 650, 110, 650, dotRadius, levelLineColor, 'line'),
        new Line(0, 790, 110, 790, dotRadius, levelLineColor, 'line'),
        new Line(840, 60, 960, 60, dotRadius, levelLineColor, 'line'),
        new Line(0, 20, 200, 20, dotRadius, levelLineColor, 'line'),
        new Line(110, 790, 200, 800, dotRadius, levelLineColor, 'line'),
        new Line(0, 650, 0, 790, dotRadius, levelLineColor, 'line')
    ],
    // wall portals {line, u, side, h, name} (see portalResolve): A at (900, 470), the slot's floor, facing up (0, -1);
    // B at (200, 200) on the short wall under the shaft's ceiling, facing left (-1, 0)
    portals: [
        { line: 0, u: 0.5, side: -1, h: 45, name: 'A' },
        { line: 1, u: 0.75, side: 1, h: 45, name: 'B' }
    ],
    unlock: 0
},
{
    // Level 35, 'backboard' (TASK-354, lineK 2): the ball bounces in place on a small pad inside a closed box at the top
    // left (walls x 60/180, a ceiling, and portal A as its floor at y 470, facing up). A player line tips it off the pad
    // and it falls into A. B, on a short wall at x 300 (facing right), throws it out fast (~18 px/frame) and almost level
    // to the right. Its path passes just over a low pocket: a roof y 360 over x 600..740, a back wall at x 600 and a
    // short floor stub under the flag (640, 480); the pocket is open only to the right, and the roof reaches 50 px past
    // the pennant's tip, with no floor under the mouth. So the ball flies past the flag and on off the field unless it
    // comes back: a steep player line behind the flag (the backboard) reverses it, and it drops back flat and level
    // under the roof onto the flag. A ball that comes back steeply (a lob off a shallower line) falls through the open
    // mouth past the pennant (TASK-354 iterations.md). tests/visual/shoot.py LEVEL35_LINES; tools/route_check.py
    // pred35: the last line contact before the win (the pocket's own lines aside) is a player line with |angle| >= 60
    // deg at which vx changes sign.
    ballX: 120,
    ballY: 120,
    flagX: 640,
    flagY: 480,
    flagRotate: 0,
    lineK: 2,
    lines: [
        new Line(60, 470, 180, 470, dotRadius, levelLineColor, 'line'),
        new Line(300, 200, 300, 400, dotRadius, levelLineColor, 'line'),
        new Line(100, 200, 140, 200, dotRadius, levelLineColor, 'line'),
        new Line(60, 60, 60, 470, dotRadius, levelLineColor, 'line'),
        new Line(180, 60, 180, 470, dotRadius, levelLineColor, 'line'),
        new Line(60, 60, 180, 60, dotRadius, levelLineColor, 'line'),
        new Line(600, 360, 740, 360, dotRadius, levelLineColor, 'line'),
        new Line(600, 360, 600, 480, dotRadius, levelLineColor, 'line'),
        new Line(600, 480, 655, 480, dotRadius, levelLineColor, 'line')
    ],
    // wall portals {line, u, side, h, name} (see portalResolve): A at (120, 470), the box's floor, facing up (0, -1);
    // B at (300, 300) on the short wall right of the box, facing right (1, 0)
    portals: [
        { line: 0, u: 0.5, side: -1, h: 45, name: 'A' },
        { line: 1, u: 0.5, side: -1, h: 45, name: 'B' }
    ],
    unlock: 0
},
{
    // Level 36, 'back of the portal' (TASK-356, lineK 2): portal A sits on a 45 deg line (240,240)-(420,420) (u 0.6) and
    // faces down-left, into an L-shaped pocket under the line: a wall down from the line's lower end (x 420 to y 540)
    // and a floor (300..420, y 540), so the pocket is open only to the left. The ball starts resting on the line's back,
    // above A: the back of a portal is a wall, so it slides down over A (a contact from frame 1) and off the line's
    // lower end, down and to the right. The flag sits in a closed box at the top right that only B (on the box's right
    // wall, facing left) opens into (the flag stands on a small plinth, clear of the box's floor, so a ball under the box
    // cannot touch it), so the ball must go round and enter A through its front, moving right into the pocket's mouth.
    // It leaves moving right, so it has to turn round twice (one line turns it back left under the pocket's floor, the
    // other turns it up and right into the mouth), and one straight line cannot face both ways. tests/visual/shoot.py
    // LEVEL36_LINES; tools/route_check.py pred36: a contact with A's host line from behind, then a later teleport through A.
    ballX: 278,
    ballY: 262,
    flagX: 1000,
    flagY: 320,
    flagRotate: 0,
    lineK: 2,
    lines: [
        new Line(240, 240, 420, 420, dotRadius, levelLineColor, 'line'),
        new Line(1140, 150, 1140, 350, dotRadius, levelLineColor, 'line'),
        new Line(900, 150, 1140, 150, dotRadius, levelLineColor, 'line'),
        new Line(900, 350, 1140, 350, dotRadius, levelLineColor, 'line'),
        new Line(900, 150, 900, 350, dotRadius, levelLineColor, 'line'),
        new Line(420, 420, 420, 540, dotRadius, levelLineColor, 'line'),
        new Line(300, 540, 420, 540, dotRadius, levelLineColor, 'line'),
        new Line(975, 320, 1025, 320, dotRadius, levelLineColor, 'line')
    ],
    // wall portals {line, u, side, h, name} (see portalResolve): A at (348, 348) on the 45 deg line facing down-left
    // (-0.71, 0.71), into the pocket; B at (1140, 250) on the flag box's right wall facing left (-1, 0)
    portals: [
        { line: 0, u: 0.6, side: 1, h: 45, name: 'A' },
        { line: 1, u: 0.5, side: 1, h: 45, name: 'B' }
    ],
    unlock: 0
},
{
    // Level 37, 'round trip' (TASK-358, lineK 3): the ball and the flag are shut in a box (x 40..880, y 140..) whose
    // only way out is portal A in its floor (centre (320,720), facing up). The ball starts bouncing in place at
    // (130,480) and the flag hangs from (790,265), higher than the ball can rise: every contact is elastic, so the
    // ball's energy only changes at a teleport. B stands on a tall wall far to the right (x 1180, centre y 460,
    // facing left, outside the box). A teleport keeps the offset along the opening, so a ball that goes into A near
    // its left end leaves B near the top, and one that comes back into B near the bottom leaves A at its right end
    // faster: out high, back in low lifts the ball ~150 px. The flag is too far right of A for a free arc out of A to
    // reach even then (the safety parabola), so a third line under it has to turn the ball upward. The floor stops at
    // x 440: under the flag there is a hole (a floor there would let the ball hop up to the flag by itself), and the
    // box's right wall runs down to the field's bottom edge, so the ball can only get between the box and B's side
    // through the pair. Three lines: into A, back into B low, and up to the flag. tests/visual/shoot.py LEVEL37_LINES;
    // tools/route_check.py pred37: a teleport A -> B and a later one B -> A before the win.
    ballX: 130,
    ballY: 480,
    flagX: 790,
    flagY: 265,
    flagRotate: Math.PI,
    lineK: 3,
    lines: [
        new Line(40, 720, 440, 720, dotRadius, levelLineColor, 'line'),
        new Line(1180, 260, 1180, 660, dotRadius, levelLineColor, 'line'),
        new Line(40, 140, 40, 720, dotRadius, levelLineColor, 'line'),
        new Line(880, 140, 880, 800, dotRadius, levelLineColor, 'line'),
        new Line(40, 140, 880, 140, dotRadius, levelLineColor, 'line')
    ],
    // wall portals {line, u, side, h, name} (see portalResolve): A at (320, 720) on the box's floor facing up (0, -1);
    // B at (1180, 460) on the tall wall at the right facing left (-1, 0)
    portals: [
        { line: 0, u: 0.7, side: -1, h: 80, name: 'A' },
        { line: 1, u: 0.5, side: 1, h: 80, name: 'B' }
    ],
    unlock: 0
},
{
    // Level 38, 'skipping stone' (TASK-360, lineK 2): a solid deck (y 700) runs across the whole field between two walls.
    // The ball bounces in place on it at x 950, right of portal A, which is cut into the deck (centre (800,700), facing
    // up). B is in the left wall under the deck (centre (40,745), facing right): it throws the ball level into a low
    // tunnel (deck y 700 above, the field's bottom edge y 800 below) that has no floor up to a small ledge under the flag
    // at its right end, ~1080 px away. The deck keeps every hop low (at most 80 px for the ball's centre, so at most
    // ~390 px long) and the pit under the tunnel is out of the field, so no lob and no one or two bounces can cross it: the
    // player lays one long flat line along the tunnel and the ball skips over the pit on it like a stone on water. The
    // other line tips the ball to the left into A. A is left of the ball, so that one shallow line through the deck cannot
    // do both jobs. tests/visual/shoot.py LEVEL38_LINES; tools/route_check.py pred38: after the last teleport >= 3
    // contact runs on one flat player line, >= 5 frames without contact between them.
    ballX: 950,
    ballY: 570,
    flagX: 1239,
    flagY: 780,
    flagRotate: Math.PI / 2,
    lineK: 2,
    lines: [
        new Line(40, 700, 1240, 700, dotRadius, levelLineColor, 'line'),
        new Line(40, 480, 40, 800, dotRadius, levelLineColor, 'line'),
        new Line(1240, 480, 1240, 800, dotRadius, levelLineColor, 'line'),
        new Line(1130, 792, 1240, 792, dotRadius, levelLineColor, 'line')
    ],
    // wall portals {line, u, side, h, name} (see portalResolve): A at (800, 700) on the deck facing up (0, -1);
    // B at (40, 745) on the left wall under the deck facing right (1, 0)
    portals: [
        { line: 0, u: 760 / 1200, side: -1, h: 30, name: 'A' },
        { line: 1, u: 265 / 320, side: -1, h: 30, name: 'B' }
    ],
    unlock: 0
},
{
    // Level 39, 'two-cushion bank' (TASK-362, lineK 3): the ball bounces in place on a small pad at the top of a closed
    // chute on the left whose floor is portal A (y 720, facing up). A player line tips it off the pad into A, and B (on
    // the right face of a tall shaft, centre (800,400), facing right) throws it out fast and almost level over a solid
    // block (x 800..1080, y 480..600). The flag stands on a ledge in a chamber at the top left, open only from below and
    // through the top of the shaft. Two 45 deg level walls are the cushions: the lower one (x 680..800, y 600..720) at the
    // shaft's foot turns a ball that comes in level from the right, under the block, up the shaft; the upper one
    // (x 680..800, y 80..200) at its top turns it left onto the flag. There is no floor under the block or under the
    // chamber, so a steep or slow ball drops out: only a fast, flat shot makes both banks. B's stream runs the wrong way,
    // so two player lines turn it round the block's end, down and then back left, flat onto the lower cushion.
    // TASK-363: the last two lines (a slope from the chute's top to the roof, and the shaft's right side down to the
    // field's bottom edge) shut the space under the chamber: without them a ball thrown over the roof or under the shaft's
    // foot could be bounced up to the flag by the third line, past both cushions.
    // tests/visual/shoot.py LEVEL39_LINES; tools/route_check.py pred39: after the last player-line contact the ball hits
    // the lower cushion (line 6) and then the upper one (line 7).
    ballX: 120,
    ballY: 200,
    flagX: 440,
    flagY: 240,
    flagRotate: 0,
    lineK: 3,
    lines: [
        new Line(60, 720, 180, 720, dotRadius, levelLineColor, 'line'),
        new Line(800, 200, 800, 600, dotRadius, levelLineColor, 'line'),
        new Line(100, 250, 140, 250, dotRadius, levelLineColor, 'line'),
        new Line(60, 140, 60, 720, dotRadius, levelLineColor, 'line'),
        new Line(180, 140, 180, 720, dotRadius, levelLineColor, 'line'),
        new Line(60, 140, 180, 140, dotRadius, levelLineColor, 'line'),
        new Line(680, 600, 800, 720, dotRadius, levelLineColor, 'line'),
        new Line(680, 80, 800, 200, dotRadius, levelLineColor, 'line'),
        new Line(680, 220, 680, 600, dotRadius, levelLineColor, 'line'),
        new Line(420, 80, 680, 80, dotRadius, levelLineColor, 'line'),
        new Line(420, 80, 420, 240, dotRadius, levelLineColor, 'line'),
        new Line(420, 240, 460, 240, dotRadius, levelLineColor, 'line'),
        new Line(800, 480, 1080, 480, dotRadius, levelLineColor, 'line'),
        new Line(1080, 480, 1080, 600, dotRadius, levelLineColor, 'line'),
        new Line(800, 600, 1080, 600, dotRadius, levelLineColor, 'line'),
        new Line(180, 140, 420, 80, dotRadius, levelLineColor, 'line'),
        new Line(800, 720, 800, 800, dotRadius, levelLineColor, 'line')
    ],
    // wall portals {line, u, side, h, name} (see portalResolve): A at (120, 720), the chute's floor, facing up (0, -1);
    // B at (800, 400) on the shaft's right wall facing right (1, 0)
    portals: [
        { line: 0, u: 0.5, side: -1, h: 45, name: 'A' },
        { line: 1, u: 0.5, side: -1, h: 45, name: 'B' }
    ],
    unlock: 0
},
{
    // Level 40, 'ceiling bounce' (TASK-364, lineK 2): the ball hops in place (8 px) on a shelf at the top of a closed
    // chute on the left whose floor is portal A (y 720, facing up). A player line pushes it right, off the shelf's open end,
    // into A, and B (on a short floor right of a tall wall, centre (900,420), facing up) shoots it straight up. B is
    // 300 px higher than A, so a tipped ball has far more speed than it needs to leave through the top of the field, where
    // it is lost. The flag stands in a bottle behind that wall: a slanted roof leaves only a narrow mouth at the top, next
    // to the wall. So the ball has to come down: the second line is a ceiling over B (a shallow slope falling to the right)
    // that the rising ball hits from below and that knocks it down to the left into the mouth. One straight line cannot do
    // both jobs: the shelf is joined to the chute's left wall, so the only way down is the gap on its right, and a line that
    // touches the ball and goes on to the place over B closes that gap (the ball starts so low that any line it can touch is
    // at most ~18 px above the shelf there, too low for the 20 px ball to slip under). There is no wall right of B on
    // purpose: a line inside the chute can give the ball a lot of sideways speed, and a wall would turn such a flat shot
    // back to the left, over the bottle; without it the ball flies off to the right.
    // tests/visual/shoot.py LEVEL40_LINES; tools/route_check.py pred40: after the last teleport the rising ball hits a
    // player line from below.
    ballX: 105,
    ballY: 232,
    flagX: 740,
    flagY: 520,
    flagRotate: 0,
    lineK: 2,
    lines: [
        new Line(60, 720, 180, 720, dotRadius, levelLineColor, 'line'),
        new Line(840, 420, 960, 420, dotRadius, levelLineColor, 'line'),
        new Line(60, 250, 130, 250, dotRadius, levelLineColor, 'line'),
        new Line(60, 140, 60, 720, dotRadius, levelLineColor, 'line'),
        new Line(180, 140, 180, 720, dotRadius, levelLineColor, 'line'),
        new Line(60, 140, 180, 140, dotRadius, levelLineColor, 'line'),
        new Line(840, 240, 840, 520, dotRadius, levelLineColor, 'line'),
        new Line(680, 330, 680, 520, dotRadius, levelLineColor, 'line'),
        new Line(680, 520, 840, 520, dotRadius, levelLineColor, 'line'),
        new Line(680, 330, 770, 240, dotRadius, levelLineColor, 'line')
    ],
    // wall portals {line, u, side, h, name} (see portalResolve): A at (120, 720), the chute's floor, facing up (0, -1);
    // B at (900, 420), the short floor right of the bottle, facing up (0, -1)
    portals: [
        { line: 0, u: 0.5, side: -1, h: 45, name: 'A' },
        { line: 1, u: 0.5, side: -1, h: 45, name: 'B' }
    ],
    unlock: 0
},
{
    // Level 41, 'trampoline pair' (TASK-366, lineK 1): the ball bounces in place on a small pad at (420,300) and the flag
    // stands on a ledge at the top right, 100 px higher. Every contact is elastic, so no line can lift the ball above its
    // start: a ramp towards the flag only drops it. Both portals face up: A lies on a low floor at the bottom left (centre
    // (260,740)), B on a floor 260 px higher, at the right under the flag's ledge (centre (720,480)). A ball that falls into A
    // keeps its speed and is thrown up out of B, 260 px higher than it fell from. So the one line sends the ball down
    // and to the left, away from the flag; the teleport also turns its sideways speed round (left in, right out), so it
    // comes out of B in an arc to the right, over the ledge's edge and down onto the flag. B, close to the flag, is
    // the trap: a ball that drops into B comes out of A and gets 260 px less high. tests/visual/shoot.py LEVEL41_LINES;
    // tools/route_check.py pred41: a teleport from falling to rising, after which the ball gets higher than ever before it.
    ballX: 420,
    ballY: 300,
    flagX: 930,
    flagY: 200,
    flagRotate: 0,
    lineK: 1,
    lines: [
        new Line(200, 740, 320, 740, dotRadius, levelLineColor, 'line'),
        new Line(660, 480, 780, 480, dotRadius, levelLineColor, 'line'),
        new Line(395, 350, 445, 350, dotRadius, levelLineColor, 'line'),
        new Line(860, 200, 980, 200, dotRadius, levelLineColor, 'line'),
        new Line(980, 80, 980, 200, dotRadius, levelLineColor, 'line')
    ],
    // wall portals {line, u, side, h, name} (see portalResolve): A at (260, 740) on the low floor facing up (0, -1);
    // B at (720, 480) on the higher floor facing up (0, -1)
    portals: [
        { line: 0, u: 0.5, side: -1, h: 45, name: 'A' },
        { line: 1, u: 0.5, side: -1, h: 45, name: 'B' }
    ],
    unlock: 0
},
{
    // Level 42, 'the long way round' (TASK-368, lineK 4): the ball hops on a small pad at the top of a closed chute and the
    // flag hangs right next to it, 120 px to the left, on the other side of the chute's wall. The only way out of the chute
    // is portal A in its floor (centre (330,690), facing up), and B (centre (1010,534), facing right, away from the flag)
    // lets the ball out at the far side of the field, ~900 px from the flag. From there it has to come all the way back:
    // over the block that carries B (top y 415), down the valley between the block and a big wall (x 680, from the top edge
    // to y 690), left through the low tunnel under that wall and the chute (y 690..800, no floor), and up to the flag, which
    // is open only from below. Four lines, four jobs: tip the ball off the pad, turn B's stream back over the block, bounce
    // the falling ball flat into the tunnel, throw it up at the tunnel's end. The tunnel is low and long on purpose: a ball
    // that comes down the valley is steep, so without the third line it misses the tunnel, and one long floor line for the
    // last two jobs needs a long chain of hops under the ceiling. The balcony under B (y 620) keeps B's stream high, so one
    // long '/' cannot turn the stream back and be the valley's line as well.
    // TASK-369: the tunnel's roof (line 0) goes on past the chute to x 130, under the flag. With the roof ending at the chute
    // (x 260) one long, almost flat floor line did the last two jobs: the ball hopped steeply through the tunnel and straight
    // up to the flag (3-line wins). Now it comes out left of the flag and still moving left, so the last line has to send it
    // back to the right.
    // tests/visual/shoot.py LEVEL42_LINES; tools/route_check.py pred42: the ball gets >= 500 px farther from the flag than
    // it was at its start.
    ballX: 330,
    ballY: 180,
    flagX: 210,
    flagY: 100,
    flagRotate: Math.PI,
    lineK: 4,
    lines: [
        new Line(130, 690, 680, 690, dotRadius, levelLineColor, 'line'),
        new Line(1010, 415, 1010, 620, dotRadius, levelLineColor, 'line'),
        new Line(310, 200, 350, 200, dotRadius, levelLineColor, 'line'),
        new Line(260, 100, 260, 690, dotRadius, levelLineColor, 'line'),
        new Line(400, 100, 400, 690, dotRadius, levelLineColor, 'line'),
        new Line(100, 100, 400, 100, dotRadius, levelLineColor, 'line'),
        new Line(680, 0, 680, 690, dotRadius, levelLineColor, 'line'),
        new Line(910, 415, 910, 800, dotRadius, levelLineColor, 'line'),
        new Line(910, 415, 1010, 415, dotRadius, levelLineColor, 'line'),
        new Line(1010, 620, 1280, 620, dotRadius, levelLineColor, 'line')
    ],
    // wall portals {line, u, side, h, name} (see portalResolve): A at (330, 690), the chute's floor, facing up (0, -1);
    // B at (1010, 534) on the block's right wall facing right (1, 0)
    portals: [
        { line: 0, u: 200 / 550, side: -1, h: 45, name: 'A' },
        { line: 1, u: 119 / 205, side: -1, h: 45, name: 'B' }
    ],
    unlock: 0
},
{
    // Level 43, 'decoy portal' (TASK-370, layout TASK-371, lineK 3): the ball hops on a small pad at the top of a shaft at the
    // left edge. In its way stands a tower: portal A is low on its left wall (centre (600,650), facing left), the flag stands in
    // the tower's upper room (y 410..530, open only to the right), and B is in the lower room, right under the flag. The pair
    // looks like the way through the wall, but it is a decoy: B's room is closed on every side except the field's bottom edge,
    // so a ball that goes into A drops out of the field under the flag. The win never teleports: one line tips the ball off the
    // pad, a '\' line under the shaft throws it up over the tower (top y 410), and a steep '/' line at the right edge sends it
    // back left into the flag's room. Against 2-line wins (TASK-371, found by an aimed search on TASK-370's layout, where up
    // to 45% of a win's +-2 px variants won): the shaft is at the field's left edge and has a ledge (62,280)-(130,245), so one
    // long '/' line has no room to carry the ball out of it; the flag's floor is as deep as the roof (to x 870) and goes on as a roof over
    // B's room to the right edge, so nothing comes up from below. Known rest: a few pixel-exact 2-line wins (TASK-371
    // residuals.md).
    // tests/visual/shoot.py LEVEL43_LINES; tools/route_check.py pred43: no teleport, and the ball crosses A's wall above its top.
    ballX: 70,
    ballY: 145,
    flagX: 742,
    flagY: 530,
    flagRotate: 0,
    lineK: 3,
    lines: [
        new Line(600, 410, 600, 800, dotRadius, levelLineColor, 'line'),
        new Line(710, 410, 710, 800, dotRadius, levelLineColor, 'line'),
        new Line(50, 170, 90, 170, dotRadius, levelLineColor, 'line'),
        new Line(10, 90, 10, 300, dotRadius, levelLineColor, 'line'),
        new Line(130, 90, 130, 560, dotRadius, levelLineColor, 'line'),
        new Line(10, 90, 130, 90, dotRadius, levelLineColor, 'line'),
        new Line(600, 410, 870, 410, dotRadius, levelLineColor, 'line'),
        new Line(710, 530, 870, 530, dotRadius, levelLineColor, 'line'),
        new Line(870, 530, 1280, 640, dotRadius, levelLineColor, 'line'),
        new Line(62, 280, 130, 245, dotRadius, levelLineColor, 'line')
    ],
    // wall portals {line, u, side, h, name} (see portalResolve): A at (600, 650) on the tower's left wall facing left (-1, 0);
    // B at (710, 650) on the lower room's left wall facing right (1, 0)
    portals: [
        { line: 0, u: 240 / 390, side: 1, h: 45, name: 'A' },
        { line: 1, u: 240 / 390, side: -1, h: 45, name: 'B' }
    ],
    unlock: 0
},
{
    // Level 44, 'speed from height' (TASK-372, lineK 2): the ball falls freely down a wide room on the left, and portal A
    // (centre (150,700), facing up) lies on a low floor 320 px to the left of it. B (centre (620,250), facing right) is on a
    // wall over a wide pit: the far wall (x 1000) has only a window (y 380..470) and everything below it is lost. The flag
    // stands on a shelf on the back of the far wall, above the window, so the second line is needed there, to send the ball
    // back up and to the left. TASK-373, against one-line wins: the shelf is 20 px thick (the flag's pole ends on its top line,
    // so a ball that touched a single-line shelf from below won through it), and the flag stands back from the shelf's end (a
    // ball rising straight past the end must not graze it).
    // The total speed at A is always the same (elastic contacts), but only the part that goes
    // straight down into A comes out of B as speed across the pit; the sideways part comes out pointing down into the pit.
    // So the first line has to turn the ball to the left high up, and the long drop after it makes the stream reach the
    // window. A ball that is turned late, just above A, comes in flat and its stream drops into the pit.
    // tests/visual/shoot.py LEVEL44_LINES; tools/route_check.py pred44: speed straight into A >= 22 px/frame (484 px of fall).
    ballX: 470,
    ballY: 60,
    flagX: 1030,
    flagY: 330,
    flagRotate: 0,
    lineK: 2,
    lines: [
        new Line(60, 700, 240, 700, dotRadius, levelLineColor, 'line'),
        new Line(620, 0, 620, 800, dotRadius, levelLineColor, 'line'),
        new Line(1000, 0, 1000, 380, dotRadius, levelLineColor, 'line'),
        new Line(1000, 470, 1000, 800, dotRadius, levelLineColor, 'line'),
        new Line(1000, 330, 1100, 330, dotRadius, levelLineColor, 'line'),
        new Line(1000, 350, 1100, 350, dotRadius, levelLineColor, 'line'),
        new Line(1100, 330, 1100, 350, dotRadius, levelLineColor, 'line')
    ],
    // wall portals {line, u, side, h, name} (see portalResolve): A at (150, 700) on the low floor facing up (0, -1);
    // B at (620, 250) on the wall over the pit facing right (1, 0)
    portals: [
        { line: 0, u: 0.5, side: -1, h: 45, name: 'A' },
        { line: 1, u: 250 / 800, side: -1, h: 45, name: 'B' }
    ],
    unlock: 0
},
{
    // Level 45, 'redirect the geyser' (TASK-374, new layout TASK-375, lineK 2): the ball falls freely in the right room. Portal A
    // (centre (1080,750), facing up) is a low floor, only as wide as its opening, to the right of it; B (centre (110,320), facing
    // up) is the floor of a wide shaft at the left edge of the field. B is 430 px higher than A, so a ball that drops into A shoots
    // up out of B like a geyser and leaves the field (top or left edge). The flag stands far to the right, on a ledge on the
    // middle wall, behind a window (y 90..190) in the shaft's right wall. So the first line ('\') sends the ball right, into A,
    // and the second line (a '/' across the shaft at the window's height) catches the rising stream and turns it sideways through
    // the window to the ledge. Keep the ball's start (y 310) no higher than about B's floor (y 320): one line that lies under the
    // ball and also over B is then always a '\', which turns a rising ball to the left. On TASK-374's layout (ball y 150, B y 500)
    // one long flat '/' did both jobs and won. Keep A's floor short and the shaft wide (x 50..340): on a longer floor the ball bounced
    // back into A moving left, so that the stream leaned to the right and out through the window, with one line.
    // The ledge is 20 px thick (as in level 44: the flag's pole ends on its top line, so a ball touching a single line from below
    // would win), and between window and ledge is a pit.
    // tests/visual/shoot.py LEVEL45_LINES; tools/route_check.py pred45: after the teleport the next contact is a player line
    // hit by the rising ball, which turns it to the right.
    ballX: 760,
    ballY: 310,
    flagX: 550,
    flagY: 310,
    flagRotate: 0,
    lineK: 2,
    lines: [
        new Line(1030, 750, 1130, 750, dotRadius, levelLineColor, 'line'),
        new Line(50, 320, 340, 320, dotRadius, levelLineColor, 'line'),
        new Line(640, 0, 640, 800, dotRadius, levelLineColor, 'line'),
        new Line(340, 190, 340, 320, dotRadius, levelLineColor, 'line'),
        new Line(340, 0, 340, 90, dotRadius, levelLineColor, 'line'),
        new Line(340, 90, 450, 90, dotRadius, levelLineColor, 'line'),
        new Line(500, 310, 640, 310, dotRadius, levelLineColor, 'line'),
        new Line(500, 330, 640, 330, dotRadius, levelLineColor, 'line'),
        new Line(500, 310, 500, 330, dotRadius, levelLineColor, 'line')
    ],
    // wall portals {line, u, side, h, name} (see portalResolve): A at (1080, 750) on the low floor facing up (0, -1);
    // B at (110, 320), the shaft's floor, facing up (0, -1)
    portals: [
        { line: 0, u: 0.5, side: -1, h: 45, name: 'A' },
        { line: 1, u: 60 / 290, side: -1, h: 45, name: 'B' }
    ],
    unlock: 0
},
{
    // Level 46, 'backwards through the pair' (TASK-376, lineK 3): the ball hops on a small pad at the upper left. Portal A
    // (centre (60,310), facing right) is in the left wall right beside it, a nudge to the left is enough to go in: the trap. B
    // (centre (60,705), facing right) is 395 px lower, at the end of a low tunnel under the block; a ball that takes A falls out
    // of B slowly and is lost below, and it has lost all that height. The pair has to be used the other way round, A is the
    // gun's muzzle: one line tips the ball off the pad to the right, away from A, over the block's edge (x 330); it falls down the
    // gap, and a '/' line at the bottom sends it left through the tunnel into B. It comes out of A 395 px higher and with the speed
    // of the fall, flies right, over the gap and through the window (x 700, y 290..560) that a slow ball cannot
    // reach, and bounces on the platform. The third line, steep at the right edge, sends it back left onto the flag's block.
    // The flag (y 150) is higher than the ball's start (y 290) and contacts are elastic, so the height has to come from B -> A.
    // Against A -> B -> A wins (TASK-377 iterations.md; with the ball at y 200 and h 45 they were robust): a teleport mirrors the
    // offset along the opening, so one round trip can win back about 4 h (2 h per teleport) + 20 px. h is 30 (140 px) and the
    // flag is 150 px over the start. Keep 4 h + 20 below that difference.
    // Against 2-line wins (TASK-376 iterations.md): the flag stands on a closed block (to x 860) that fills the space over the
    // window, and is reached only from the right, so a line that feeds B can hardly also send the stream to the flag. On a thin
    // ledge a pixel-exact win bounced between one long '/' line and the ledge's underside.
    // tests/visual/shoot.py LEVEL46_LINES; tools/route_check.py pred46: every teleport of the win is B -> A, at least one.
    ballX: 200,
    ballY: 290,
    flagX: 745,
    flagY: 150,
    flagRotate: 0,
    lineK: 3,
    lines: [
        new Line(60, 150, 60, 370, dotRadius, levelLineColor, 'line'),
        new Line(60, 640, 60, 770, dotRadius, levelLineColor, 'line'),
        new Line(170, 325, 230, 325, dotRadius, levelLineColor, 'line'),
        new Line(60, 370, 330, 370, dotRadius, levelLineColor, 'line'),
        new Line(330, 370, 330, 640, dotRadius, levelLineColor, 'line'),
        new Line(60, 640, 330, 640, dotRadius, levelLineColor, 'line'),
        new Line(700, 150, 860, 150, dotRadius, levelLineColor, 'line'),
        new Line(860, 150, 860, 290, dotRadius, levelLineColor, 'line'),
        new Line(700, 290, 860, 290, dotRadius, levelLineColor, 'line'),
        new Line(700, 560, 1060, 560, dotRadius, levelLineColor, 'line'),
        new Line(700, 560, 700, 800, dotRadius, levelLineColor, 'line'),
        new Line(700, 0, 700, 290, dotRadius, levelLineColor, 'line')
    ],
    // wall portals {line, u, side, h, name} (see portalResolve): A at (60, 310) on the left wall beside the pad facing right
    // (1, 0); B at (60, 705) on the tunnel's end wall facing right (1, 0)
    portals: [
        { line: 0, u: 160 / 220, side: -1, h: 30, name: 'A' },
        { line: 1, u: 65 / 130, side: -1, h: 30, name: 'B' }
    ],
    unlock: 0
},
{
    // Level 47, 'overshoot and come back' (TASK-378, lineK 3): B (centre (60,110), facing right) shoots the ball along the top of a
    // long deck (y 180, to x 900). The flag hangs right under that deck, on a shelf (y 340) in a pocket that is closed at the top, at the
    // left and, by the deck's long lip (x 900, down to y 560), at the right: the only way in is from below, through the gap between
    // the shelf's end (x 760) and the lip. So the stream flies close over the flag, and the ball has to
    // pass it, go on past the end of the deck and come back under it: line 1 feeds the ball (330,400) into portal A (centre
    // (660,770), facing up), line 2, steep beyond the deck, stops the stream and sends it down and back, line 3, flat
    // below the gap, bounces it up into the pocket. The flag is higher than the ball's start and contacts are elastic, so the height
    // has to come from A -> B.
    // Against 2-line wins (TASK-378, TASK-379 iterations.md): the lip is long, so that one tall steep line cannot throw the ball in from
    // the side; A is left of the gap and its floor is only as wide as its opening, so that neither the floor nor the '\' feed line
    // is a trampoline under the gap; the backstop right of A goes up to the shelf's end and leans out to the right, so that a ball coming
    // back is sent down from it. TASK-379: it used to end at (748,560), and its free tip kicked a ball up into the pocket that had
    // zigzagged down between one tall line and the lip; with the lip at y 480 a ball could also climb between the backstop and one line.
    // tests/visual/shoot.py LEVEL47_LINES; tools/route_check.py pred47: over the flag, beyond the deck's end and back.
    ballX: 330,
    ballY: 400,
    flagX: 600,
    flagY: 340,
    flagRotate: 0,
    lineK: 3,
    lines: [
        new Line(60, 30, 60, 180, dotRadius, levelLineColor, 'line'),
        new Line(612, 770, 708, 770, dotRadius, levelLineColor, 'line'),
        new Line(300, 435, 360, 435, dotRadius, levelLineColor, 'line'),
        new Line(60, 180, 900, 180, dotRadius, levelLineColor, 'line'),
        new Line(900, 180, 900, 560, dotRadius, levelLineColor, 'line'),
        new Line(520, 180, 520, 360, dotRadius, levelLineColor, 'line'),
        new Line(520, 340, 760, 340, dotRadius, levelLineColor, 'line'),
        new Line(520, 360, 760, 360, dotRadius, levelLineColor, 'line'),
        new Line(760, 340, 760, 360, dotRadius, levelLineColor, 'line'),
        new Line(760, 360, 708, 770, dotRadius, levelLineColor, 'line')
    ],
    // wall portals {line, u, side, h, name} (see portalResolve): A at (660, 770) on the floor facing up (0, -1); B at (60, 110) on
    // the wall at the deck's left end facing right (1, 0)
    portals: [
        { line: 1, u: 0.5, side: -1, h: 45, name: 'A' },
        { line: 0, u: 80 / 150, side: -1, h: 45, name: 'B' }
    ],
    unlock: 0
},
{
    // Level 48, 'ski jump' (TASK-380, layout of TASK-381, lineK 2): the flag (1040,520) stands in a pit behind a wall whose top (840,230) is
    // higher than the ball's start (120,440). Line 1, a '\' under the ball, sends it into portal A (centre (400,760), low on the pillar,
    // facing left); B (centre (440,455), on the pillar's other side, 305 px higher, facing right) gives the height. The stream runs down
    // along the in-run slope and would fall out of the field: line 2 is the ramp across the slope's lower half; the ball leaves
    // it upwards at y ~655 and flies over the wall's top into the pit.
    // Against 1-line wins (artifacts/TASK-381/iterations.md): the ceiling (y 400) covers the start and ends as a roof over B; the in-run goes down
    // to the field's floor, so that a feed line drawn on through A stays under it and cannot also be the ramp; the pit's floor and
    // the wall's foot are high (y 520), so that a ball that stays low runs out under the pit and never comes back into the gap; the
    // pit's right wall goes up to y 300, so that nothing comes in from the right.
    // tests/visual/shoot.py LEVEL48_LINES; tools/route_check.py pred48: up from a player line, then over the wall's top.
    ballX: 120,
    ballY: 440,
    flagX: 1040,
    flagY: 520,
    flagRotate: 0,
    lineK: 2,
    lines: [
        new Line(400, 400, 400, 800, dotRadius, levelLineColor, 'line'),
        new Line(440, 400, 440, 505, dotRadius, levelLineColor, 'line'),
        new Line(0, 400, 700, 400, dotRadius, levelLineColor, 'line'),
        new Line(440, 505, 680, 800, dotRadius, levelLineColor, 'line'),
        new Line(840, 230, 871, 520, dotRadius, levelLineColor, 'line'),
        new Line(871, 520, 1170, 520, dotRadius, levelLineColor, 'line'),
        new Line(1170, 300, 1170, 520, dotRadius, levelLineColor, 'line')
    ],
    // wall portals {line, u, side, h, name} (see portalResolve): A at (400, 760) on the pillar's left side facing left (-1, 0); B at
    // (440, 455) on its right side facing right (1, 0)
    portals: [
        { line: 0, u: 360 / 400, side: 1, h: 30, name: 'A' },
        { line: 1, u: 55 / 105, side: -1, h: 30, name: 'B' }
    ],
    unlock: 0
},
{
    // Level 49, 'switchback' (TASK-382, layout of TASK-383, lineK 3): the ball zigzags down a staircase and turns round at each player
    // line. Deck 1 (under the ball, with a stop behind it) sends it to the right; line 1, upright beyond the deck's end, turns it back to the left under the
    // deck; line 2, a steep '\' at the left edge, turns it to the right again, under deck 2 and into portal A (centre (480,720), facing
    // left). B (centre (640,150), facing right) sends the stream along deck 3; line 3, beyond its end, turns it back to the left
    // under the deck, where the flag (760,420) stands.
    // Against fewer lines (artifacts/TASK-383/iterations.md): under B the wall leans out to the right, (640,225)-(700,450), so a ball that misses
    // line 1 and hops off deck 2 is thrown down and leaves the field; an upright wall there threw it back over deck 2 (it did line 1's
    // job). The floor under the flag goes to the field's edge and is double, with its left end closed by the leaning wall: the right half
    // is entered only through B, and no ball gets between the two floors to touch the flag from below.
    // tests/visual/shoot.py LEVEL49_LINES; tools/route_check.py pred49: turns round at >= 3 different lines, >= 2 of them the player's.
    ballX: 110,
    ballY: 195,
    flagX: 760,
    flagY: 420,
    flagRotate: 0,
    lineK: 3,
    lines: [
        new Line(480, 540, 480, 800, dotRadius, levelLineColor, 'line'),
        new Line(640, 60, 640, 225, dotRadius, levelLineColor, 'line'),
        new Line(70, 150, 70, 200, dotRadius, levelLineColor, 'line'),
        new Line(70, 200, 330, 290, dotRadius, levelLineColor, 'line'),
        new Line(220, 540, 480, 540, dotRadius, levelLineColor, 'line'),
        new Line(640, 225, 1040, 225, dotRadius, levelLineColor, 'line'),
        new Line(692, 420, 1280, 420, dotRadius, levelLineColor, 'line'),
        new Line(700, 450, 1280, 450, dotRadius, levelLineColor, 'line'),
        new Line(640, 225, 700, 450, dotRadius, levelLineColor, 'line')
    ],
    // wall portals {line, u, side, h, name} (see portalResolve): A at (480, 720) on the pillar's left side facing left (-1, 0); B at
    // (640, 150) on the wall's right side facing right (1, 0)
    portals: [
        { line: 0, u: 180 / 260, side: 1, h: 30, name: 'A' },
        { line: 1, u: 90 / 165, side: -1, h: 30, name: 'B' }
    ],
    unlock: 0
},
{
    // Level 50, 'bridge over the trap' (TASK-384, layout TASK-385, lineK 2): the ball hangs right over portal B (centre (590,480), facing
    // up), and B is a trap: it drops the ball to A (centre (650,762), facing right, 282 px lower), and the stream leaves the field at the
    // bottom. Line 1, a steep '\' across B's opening, is a bridge: the ball rolls over B and flies off to the right. Line 2, beyond the
    // corridor's mouth, sends it back to the left into A. Now the pair lifts the ball by 282 px: it comes up out of B, hits the
    // bridge from below and flies to the left, to the flag (180,280), which stands 60 px higher than the start.
    // Against fewer lines (artifacts/TASK-384/iterations.md): the ceiling (650,700)-(930,742) over A falls to a narrow mouth, so that no
    // single line can catch the trap's stream and also bring the ball back from B a second time; the roof over the flag stops lobs.
    // Against wins without the bridge (artifacts/TASK-385/iterations.md): the ball starts over the left end of B's opening, so that the
    // trap's stream leaves A at its lowest point, 11 px above the field's edge; and the curtain (360,160)-(360,220) stops the lobs
    // that come out of B without touching the bridge (the bridge's underside makes the stream flat enough to pass under it).
    // tests/visual/shoot.py LEVEL50_LINES; tools/route_check.py pred50: over B's opening on a player line first, then into A.
    ballX: 563,
    ballY: 340,
    flagX: 180,
    flagY: 280,
    flagRotate: 0,
    lineK: 2,
    lines: [
        new Line(650, 480, 650, 800, dotRadius, levelLineColor, 'line'),
        new Line(520, 480, 650, 480, dotRadius, levelLineColor, 'line'),
        new Line(60, 280, 300, 280, dotRadius, levelLineColor, 'line'),
        new Line(60, 160, 60, 280, dotRadius, levelLineColor, 'line'),
        new Line(650, 700, 930, 742, dotRadius, levelLineColor, 'line'),
        new Line(60, 160, 360, 160, dotRadius, levelLineColor, 'line'),
        new Line(360, 160, 360, 220, dotRadius, levelLineColor, 'line')
    ],
    // wall portals {line, u, side, h, name} (see portalResolve): A at (650, 762) on the pillar's right side facing right (1, 0); B at
    // (590, 480) on the floor's upper side facing up (0, -1)
    portals: [
        { line: 0, u: 282 / 320, side: -1, h: 28, name: 'A' },
        { line: 1, u: 70 / 130, side: -1, h: 28, name: 'B' }
    ],
    unlock: 0
},
{
    // Level 51, 'portal elevator' (TASK-386, lineK 1): the flag (650,240) stands on the upper floor, right over the ball (700,470), and 230 px
    // higher than its start. Every contact is elastic, so no line can throw the ball up there. The pair is the elevator: A (centre
    // (1100,700), facing left) is its door at the bottom right, B (centre (180,150), facing right) its door at the top left, 550 px
    // higher. A faces left and B right, so the ball keeps its velocity: it walks in to the right at the bottom and walks
    // out to the right at the top, over the gap between B and the flag's floor. The one line leads the ball down and away from the
    // flag to A, fast and flat enough to cross that gap. tests/visual/shoot.py LEVEL51_LINES; tools/route_check.py pred51: a
    // teleport puts the ball out >= 100 px above its start, where it has never been before.
    ballX: 700,
    ballY: 470,
    flagX: 650,
    flagY: 240,
    flagRotate: 0,
    lineK: 1,
    lines: [
        new Line(1100, 480, 1100, 800, dotRadius, levelLineColor, 'line'),
        new Line(180, 60, 180, 260, dotRadius, levelLineColor, 'line'),
        new Line(540, 240, 720, 240, dotRadius, levelLineColor, 'line'),
        new Line(720, 110, 720, 240, dotRadius, levelLineColor, 'line')
    ],
    // wall portals {line, u, side, h, name} (see portalResolve): A at (1100, 700) on the right wall facing left (-1, 0); B at
    // (180, 150) on the left wall facing right (1, 0)
    portals: [
        { line: 0, u: 220 / 320, side: 1, h: 40, name: 'A' },
        { line: 1, u: 90 / 200, side: -1, h: 40, name: 'B' }
    ],
    unlock: 0
},
{
    // Level 52, 'tiny portal funnel' (TASK-388, lineK 4): portal A (centre (480,780), facing up) is barely wider than the ball (h 18) and lies
    // in a closed pit: a 130 px high lip on its right, a low roof over it that goes on to the field's left edge. The ball bounces in place on
    // its pad; line 1 tips it into the shaft on the right. At the
    // shaft's foot it falls fast, and the gap over the lip is too flat for a direct shot into the opening: one line throws the ball
    // over A. So the player builds a funnel over A: a right wall under the shaft (line 2) throws the ball over the lip, a left wall
    // beyond A (line 3) turns it back down, against the lip and into the opening. B (centre (1240,720), facing left) lies in the
    // right half behind a leaning wall; line 4 sends its stream up to the flag (1150,245) on the deck. The leaning wall throws
    // a ball that line 4 missed down out of the field, and the curtain (1100,130)-(1100,180) stops rebounds from high up.
    // TASK-389: the closed left side, the 26 px gap and the deep pit just above the field's edge are there against wins with ONE wall at A;
    // the lean of the wall and the short deck against wins without line 4. The second line under the deck (y 265) keeps a ball that flies
    // straight up from touching the flag's foot through the deck.
    // tests/visual/shoot.py LEVEL52_LINES; tools/route_check.py pred52: within 60 frames before a teleport through A the ball bounces
    // off two player lines in turn, one on each side of the ball.
    ballX: 480,
    ballY: 120,
    flagX: 1150,
    flagY: 245,
    flagRotate: 0,
    lineK: 4,
    lines: [
        new Line(450, 780, 510, 780, dotRadius, levelLineColor, 'line'),
        new Line(1240, 130, 1240, 780, dotRadius, levelLineColor, 'line'),
        new Line(510, 650, 510, 800, dotRadius, levelLineColor, 'line'),
        new Line(0, 624, 560, 624, dotRadius, levelLineColor, 'line'),
        new Line(560, 200, 560, 624, dotRadius, levelLineColor, 'line'),
        new Line(620, 80, 620, 624, dotRadius, levelLineColor, 'line'),
        new Line(455, 200, 505, 200, dotRadius, levelLineColor, 'line'),
        new Line(880, 0, 720, 800, dotRadius, levelLineColor, 'line'),
        new Line(1100, 245, 1240, 245, dotRadius, levelLineColor, 'line'),
        new Line(1100, 130, 1240, 130, dotRadius, levelLineColor, 'line'),
        new Line(1100, 130, 1100, 180, dotRadius, levelLineColor, 'line'),
        new Line(1100, 265, 1240, 265, dotRadius, levelLineColor, 'line')
    ],
    // wall portals {line, u, side, h, name} (see portalResolve): A at (480, 780) on the pit's floor facing up (0, -1); B at
    // (1240, 720) on the right wall facing left (-1, 0)
    portals: [
        { line: 0, u: 0.5, side: -1, h: 18, name: 'A' },
        { line: 1, u: 590 / 650, side: 1, h: 18, name: 'B' }
    ],
    unlock: 0
}
)
// TASK-177: stable source ids. srcId = the level's definition number (1-based, the order above, never
// renumbered). Tools and tests address a level by srcId through levelBySrc(n) (index into the reordered levels).
// TASK-247: srcId 8, 11, 14, 27 and 29 were removed from the game; TASK-299: srcId 25, 28, 30 and 32 too; TASK-308: srcId 7. Their
// definitions are null placeholders above so every remaining level keeps its srcId. levelBySrc() returns -1 for
// them; saved data naming them (bp.progress.v1, bp.lines.v1, bp.stats.v1) is ignored on load and left as stored.
// TASK-299: the play order is the explicit srcId list LEVEL_ORDER (the user's order): the first 16 (17 since TASK-350
// added srcId 33 after 26, 18 since TASK-352 added srcId 34 after 33, 19 since TASK-354 added srcId 35 after 34, 20 since TASK-356 added srcId 36 after 35, 21 since TASK-358 added srcId 37 after 36, 22 since TASK-360 added srcId 38 after 37, 23 since TASK-362 added srcId 39 after 38, 24 since TASK-364 added srcId 40 after 39, 25 since TASK-366 added srcId 41 after 40, 26 since TASK-368 added srcId 42 after 41, 27 since TASK-370 added srcId 43 after 42, 28 since TASK-372 added srcId 44 after 43, 29 since TASK-374 added srcId 45 after 44, 30 since TASK-376 added srcId 46 after 45, 31 since TASK-378 added srcId 47 after 46, 32 since TASK-380 added srcId 48 after 47, 33 since TASK-382 added srcId 49 after 48, 34 since TASK-384 added srcId 50 after 49, 35 since TASK-386 added srcId 51 after 50, 36 since TASK-388 added srcId 52 after 51) are the upper route, the last 6 (TASK-308) the lower layer (route-map floor row). 'next level' follows it; after the last one the win
// window shows 'Thanks for playing!'. It must name every defined srcId exactly once (checked here at load and by
// tests/levels/order_check.mjs).
const LEVEL_ORDER = [1, 3, 18, 21, 15, 12, 19, 17, 22, 31, 13, 16, 20, 23, 24, 26, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 2, 4, 5, 6, 9, 10]
levels.forEach((l, i) => { if (l) l.srcId = i + 1 })
levels = levels.filter(l => l)
{
    const defined = levels.map(l => l.srcId).sort((a, b) => a - b)
    const ordered = LEVEL_ORDER.slice().sort((a, b) => a - b)
    if (defined.join() !== ordered.join() || new Set(LEVEL_ORDER).size !== LEVEL_ORDER.length)
        throw new Error('LEVEL_ORDER ' + LEVEL_ORDER.join() + ' does not name every defined srcId (' + defined.join() + ') exactly once')
    const bySrc = new Map(levels.map(l => [l.srcId, l]))
    levels = LEVEL_ORDER.map(n => bySrc.get(n))
}
function levelBySrc(n)
{
    return levels.findIndex(l => l.srcId === n)
}
// Every level is open from the start (no need to win the previous one); a win still
// marks it completed (unlock 2, coral in the level grid).
for (const l of levels) l.unlock = Math.max(l.unlock || 0, 1)
// TASK-178: saved progress. The solved levels are stored by srcId (never by play-order index) under
// the key PROGRESS_STORE as JSON {solved: [srcId, ...]}. TASK-184: storage goes through the platform
// facade (platform.js, PLATFORM.storage); boot (index.html) reads the key with getMany before the
// first frame and passes the result to loadProgress. Blocked storage or an invalid value means
// nothing solved, without console errors.
const PROGRESS_STORE = 'bp.progress.v1'
function progressSolved()
{
    return levels.filter(l => l.unlock == 2).map(l => l.srcId).sort((a, b) => a - b)
}
// values: the PLATFORM.storage.getMany result ({key: string | null})
function loadProgress(values)
{
    let solved = []
    try
    {
        const v = JSON.parse(values && values[PROGRESS_STORE])
        if (v && Array.isArray(v.solved)) solved = v.solved
    }
    catch (e) { solved = [] }
    for (const id of solved)
    {
        const i = Number.isInteger(id) ? levelBySrc(id) : -1
        if (i >= 0) levels[i].unlock = 2
    }
}
function saveProgress()
{
    return PLATFORM.storage.setMany({ [PROGRESS_STORE]: JSON.stringify({ solved: progressSolved() }) })
}
let thisLevel = 0