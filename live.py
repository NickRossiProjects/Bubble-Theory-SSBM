"""Stage-view heatmap window, without drawing over the game. Offline and replays only.

  python live.py --replay game.slp            # play back a saved replay
  python live.py                              # attach to a running Slippi Dolphin
"""
import argparse

import melee

import common
import reach
import stats

SCALE = 4                                  # screen pixels per game unit
VIEW_X, VIEW_Y = (-150, 150), (-70, 150)


def states(args):
    if args.replay:
        console = melee.Console(is_dolphin=False, path=args.replay, allow_old_version=True)
    else:
        console = melee.Console(is_remote=True, slippi_port=args.slippi_port)
    if not console.connect():
        raise SystemExit("Could not connect. Is Slippi running with a match open?")
    while True:
        gs = console.step()
        if gs is None:
            if args.replay:
                return
            continue
        if gs.players:
            yield gs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--replay")
    ap.add_argument("--slippi-port", type=int, default=51441)
    common.add_arguments(ap)
    args = ap.parse_args()

    import pygame
    pygame.init()
    size = ((VIEW_X[1] - VIEW_X[0]) * SCALE, (VIEW_Y[1] - VIEW_Y[0]) * SCALE)
    screen = pygame.display.set_mode(size)
    clock = pygame.time.Clock()
    font = pygame.font.Font(None, 24)
    window = max(1, min(60, args.window))
    on = common.enabled(args)

    def to_screen(x, y):
        return int((x - VIEW_X[0]) * SCALE), int((VIEW_Y[1] - y) * SCALE)

    for gs in states(args):
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                return
            if e.type == pygame.KEYDOWN and e.key in (pygame.K_UP, pygame.K_DOWN):
                window = min(60, max(1, window + (1 if e.key == pygame.K_UP else -1)))
        players = [(port, gs.players[port]) for port in sorted(set(args.ports))
                   if port in gs.players and gs.players[port].character in stats.CHARACTERS]
        screen.fill((24, 24, 24))
        pygame.draw.line(screen, (130, 130, 130), to_screen(VIEW_X[0], 0), to_screen(VIEW_X[1], 0))
        for row, (port, p) in enumerate(players):
            grid, grabs = reach.compute(p, window, None, on, common.cell(args), split_grabs=True,
                                        off=common.moves_off(args))
            grid, grabs = common.select(grid, grabs, args.grab_colour)
            img = common.heat_rgba(grid, window, args.contrast,
                                   port if len(players) > 1 else None,
                                   show=args.show, width=common.line_width(args),
                                   grabs=grabs, detail=common.detail(args), react=(args.react_first, args.react))
            surf = pygame.image.frombuffer(img.tobytes(), img.shape[1::-1], "RGBA")
            wide = (int((reach.X_MAX - reach.X_MIN) * SCALE),
                    int((reach.Y_MAX - reach.Y_MIN) * SCALE))
            screen.blit(pygame.transform.smoothscale(surf, wide),
                        to_screen(p.position.x + reach.X_MIN, p.position.y + reach.Y_MAX))
            colour = common.PORT_COLOURS[port]
            pygame.draw.circle(screen, colour, to_screen(p.position.x, p.position.y), 6)
            label = f"P{port} {p.character.name} {p.action.name}  {window}f"
            screen.blit(font.render(label, True, colour), (8, 8 + 20 * row))
        pygame.display.flip()
        if args.replay:
            clock.tick(60)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Closed.")
