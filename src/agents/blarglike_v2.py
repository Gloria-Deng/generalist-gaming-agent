import io
from collections import deque

import numpy as np
from PIL import Image
from gga.protocol import Action


class DungeonExplorer:
    """Track tile colors and confirm each movement before using another battery charge."""

    moves = ((0, 1, 'ArrowRight'), (1, 0, 'ArrowDown'), (0, -1, 'ArrowLeft'), (-1, 0, 'ArrowUp'))

    def __init__(self, harvest=False, parity=False, flip=False, route=False,
                 flower_bonus=8., battery_bonus=0., detour=.8, flip_radius=4):
        self.harvest = harvest
        self.parity = parity
        self.flip = flip
        self.route = route
        self.flower_bonus = flower_bonus
        self.battery_bonus = battery_bonus
        self.detour = detour
        self.flip_radius = flip_radius
        self.last_bump = -10.
        self.origin = None
        self.sent_at = -1.
        self.blocked = {}
        self.last_board = None
        self.last_start = -10.
        self.visits = {}

    def board(self, jpeg):
        with Image.open(io.BytesIO(jpeg)) as image:
            w, h = image.size
            hud = np.asarray(image.crop((round(173*w/1600), round(9*h/1000),
                                        round(243*w/1600), round(26*h/1000))).convert('L')
                             .resize((70, 17))) > 125
            single_digit = not hud[:, 10:20].any()
            first_digit, zero_digit = hud[:, :10], hud[:, 50:60]
            low_battery = single_digit and first_digit.any()
            flat_battery = low_battery and np.count_nonzero(first_digit ^ zero_digit) < 7
            # Detect the visible playfield inside the black margins.
            small = np.asarray(image.resize((320, 200), Image.Resampling.NEAREST), dtype=np.int16)
            r, g, b = small.transpose(2, 0, 1)
            field = (b > r + 14) & (g > 12) & (b > 43)
            rows = np.flatnonzero(field.mean(axis=1) > .48)
            cols = np.flatnonzero(field.mean(axis=0) > .45)
            if rows.size < 110 or cols.size < 210:
                return None
            bounds = (round(cols[0]*w/320), round(rows[0]*h/200),
                      round((cols[-1]+1)*w/320), round((rows[-1]+1)*h/200))
            grid = np.asarray(image.crop(bounds).resize((480, 320)), dtype=np.int16)
        r, g, b = grid.transpose(2, 0, 1)

        def counts(red, green, blue, tolerance):
            mask = (abs(r-red) < tolerance) & (abs(g-green) < tolerance) & (abs(b-blue) < tolerance)
            return mask.reshape(20, 16, 30, 16).sum(axis=(1, 3))

        walls = counts(104, 141, 178, 24) >= 30
        walls[[0, -1], :] = True
        walls[:, [0, -1]] = True
        yellow = counts(254, 231, 97, 45)
        if yellow.max() < 8:
            return None
        player = tuple(map(int, np.unravel_index(yellow.argmax(), yellow.shape)))
        pink_pixels = (r > 150) & (r > g+54) & (b > g-23) & (b < g+29) & (b > 65)
        pink = pink_pixels.reshape(20, 16, 30, 16).sum(axis=(1, 3)) > 7
        orange = counts(247, 118, 34, 40) > 9
        stair_pixels = (r > 135) & (g > r+8) & (b > g+5)
        blue = stair_pixels.reshape(20, 16, 30, 16).sum(axis=(1, 3))
        candidates = (counts(160, 194, 229, 20) >= 7) & (blue >= 21)
        blue = np.where(candidates, blue, 0)
        exit_tile = tuple(map(int, np.unravel_index(blue.argmax(), blue.shape))) if blue.any() else None
        walls[pink | orange] = False
        walls[player] = False
        if exit_tile is not None:
            walls[exit_tile] = False
        return player, walls, pink, orange, exit_tile, low_battery, flat_battery

    def paths(self, start, walls, end, now):
        queue = deque([start])
        paths = {start: (0, None, None)}
        while queue:
            cell = queue.popleft()
            distance, first_key, first_cell = paths[cell]
            if cell == end and cell != start:
                continue
            for dy, dx, key in self.moves:
                other = cell[0] + dy, cell[1] + dx
                if not (0 <= other[0] < 20 and 0 <= other[1] < 30):
                    continue
                if walls[other] or other in paths or self.blocked.get((cell, other), -1) > now:
                    continue
                paths[other] = distance+1, first_key or key, first_cell or other
                queue.append(other)
        return paths

    def step(self, obs, tools):
        now = obs.elapsed_s
        state = self.board(obs.image)
        if state is None or self.harvest and state[-1]:
            self.origin = self.last_board = None
            if now - self.last_start >= .8:
                self.last_start = now
                return Action('press_key', {'key': 'r', 'hold_ms': 50})
            return Action('skip')
        start, walls, flowers, batteries, exit_tile, low_battery, _ = state
        if self.flip and now - self.last_bump < .38:
            return Action('skip')
        # A floor transition invalidates any previously rejected wall crossing.
        layout = walls[2:-2:3, 2:-2:3].tobytes()
        if self.last_board != layout:
            self.blocked.clear()
            self.visits.clear()
            self.last_board = layout
        if self.origin == start:
            if now-self.sent_at < .57:
                return Action('skip')
            self.blocked[start, self.expected] = now + 3.
        self.origin = None
        paths = self.paths(start, walls, exit_tile, now)
        if self.flip and now-self.last_bump > 2.0:
            nearby = [paths[cell][0] for cell in zip(*np.nonzero(flowers)) if cell != start and cell in paths]
            even = min((d for d in nearby if d % 2 == 0), default=100)
            odd = min((d for d in nearby if d % 2 == 1), default=100)
            # Spending one charge on a wall lets mobile targets change square color
            # while the player stays put. A flower restores ten charges on contact.
            if even <= self.flip_radius and odd > even+1 and (exit_tile not in paths or paths[exit_tile][0] > 1):
                for dy, dx, key in self.moves:
                    y, x = start[0]+dy, start[1]+dx
                    if 0 <= y < 20 and 0 <= x < 30 and walls[y, x]:
                        self.last_bump = now
                        return Action('press_key', {'key': key, 'hold_ms': 50})
        targets = []
        through_exit = self.paths(exit_tile, walls, None, now) if self.route and exit_tile in paths else {}
        if exit_tile in paths and exit_tile != start:
            distance = paths[exit_tile][0]
            targets.append((distance+2.0 if self.harvest else distance*.70, exit_tile))
        bonuses = ((flowers, self.flower_bonus), (batteries, self.battery_bonus+(5.5 if low_battery else 3.5))) if self.harvest else ((flowers, 3.5), (batteries, 1.5))
        for mask, bonus in bonuses:
            for cell in zip(*np.nonzero(mask)):
                if cell in paths and cell != start:
                    distance = paths[cell][0]
                    # A moving flower normally changes square color every turn too.
                    # Only an odd-distance flower can be adjacent before a later step.
                    if self.parity and mask is flowers and distance % 2 == 0:
                        continue
                    rank = distance - bonus
                    if through_exit and cell in through_exit:
                        extra = max(0, distance + through_exit[cell][0] - paths[exit_tile][0])
                        rank += self.detour * extra
                    targets.append((rank, cell))
        if not targets:
            for cell, (distance, _, _) in paths.items():
                if distance:
                    targets.append((distance+self.visits.get(cell, 0)*4, cell))
        if not targets:
            return Action('press_key', {'key': 'r', 'hold_ms': 50})
        _, target = min(targets)
        _, key, expected = paths[target]
        self.visits[start] = self.visits.get(start, 0) + 1
        self.origin, self.expected, self.sent_at = start, expected, now
        return Action('press_key', {'key': key, 'hold_ms': 50})



class Agent(DungeonExplorer):
    def __init__(self):
        super().__init__(harvest=True, parity=True)
