"""Build and extract Asteroid Capitalist policies from the v43 notebook."""

import argparse
import json
from pathlib import Path


MATCH_TRACKS = '''def _match(now, before, dt, lo, hi, default):
    """Match each earlier silhouette to at most one current object."""
    pairs = []
    for i, (x, y, *_size) in enumerate(now):
        for j, (px, py, *_previous_size) in enumerate(before):
            dx, dy = x - px, y - py
            distance = math.hypot(dx, dy)
            if lo <= distance <= hi:
                fit = distance if default is None else math.hypot(dx - default[0] * dt, dy - default[1] * dt)
                pairs.append((fit, i, j, dx / dt, dy / dt))

    velocity = {}
    used = set()
    for _, i, j, vx, vy in sorted(pairs):
        if i not in velocity and j not in used:
            velocity[i] = (vx, vy)
            used.add(j)

    missing = default or (None, None)
    return [(x, y, *velocity.get(i, missing), max(w, h))
            for i, (x, y, _, w, h) in enumerate(now)]
'''
VARIANTS = ('baseline', 'pickup', 'steering', 'tracking', 'coverage')


def split_source(notebook):
    for cell in notebook['cells']:
        source = ''.join(cell.get('source', []))
        if source.startswith('%%writefile /kaggle/working/solvers/asteroid_capitalist.py\n'):
            directive, _, body = source.partition('\n')
            return cell, directive, body
    raise ValueError('Asteroid Capitalist cell missing')


def revise(source, variant):
    if variant == 'baseline':
        return source
    # Frames 0–11 simulate the previously issued command. The first point
    # after executing a full turn of the candidate command is frame 23.
    old = '            x, y = traj[11][0], traj[11][1]\n'
    if source.count(old) != 1:
        raise ValueError('Expected the v43 position calculation')
    if variant in ('pickup', 'coverage'):
        source = source.replace(old, '            x, y = traj[23 if self.powerups else 11][:2]\n')
    else:
        source = source.replace(old, '            x, y = traj[23][:2]\n')
    if variant == 'tracking':
        start = source.index('def _match(')
        finish = source.index('\n\ndef _sim(', start)
        source = source[:start] + MATCH_TRACKS + source[finish:]
    if variant == 'coverage':
        old_aim = '''        if target is None:
            return (min(me[0] + 600, W - 50), me[1])
'''
        new_aim = '''        if target is None:
            for x, y, vx, vy, _ in enemies:
                x, y = x + vx * TURN, y + vy * TURN
                if -20 <= x < me[0] - 40:
                    d = math.hypot(x - me[0], y - me[1])
                    if best is None or d < best:
                        best, target = d, (x, y, vx, vy)
        if target is None:
            return (min(me[0] + 600, W - 50), me[1])
'''
        if source.count(old_aim) != 1:
            raise ValueError('Expected the v43 aiming fallback')
        source = source.replace(old_aim, new_aim)
    return source


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('base', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--variant', choices=VARIANTS)
    args = parser.parse_args()
    notebook = json.loads((args.base / 'submission.ipynb').read_text(encoding='utf-8'))
    cell, directive, source = split_source(notebook)
    args.output.mkdir(parents=True, exist_ok=True)

    if args.variant is None:
        for variant in VARIANTS:
            policy = revise(source, variant) + '\n\nAgent = Solver\n'
            compile(policy, variant, 'exec')
            (args.output / f'{variant}.py').write_text(policy, encoding='utf-8')
        return

    policy = revise(source, args.variant)
    compile(policy, args.variant, 'exec')
    cell.update(source=(directive + '\n' + policy).splitlines(keepends=True), execution_count=None, outputs=[])
    metadata = json.loads((args.base / 'kernel-metadata.json').read_text(encoding='utf-8'))
    account = metadata['id'].split('/')[0]
    metadata.update(id=f'{account}/gga-v45-asteroid-{args.variant}', title=f'GGA v45 Asteroid {args.variant}')
    metadata['kernel_sources'] = [*metadata['kernel_sources'], 'local/gga-sglang-cache-builder']
    (args.output / 'submission.ipynb').write_text(json.dumps(notebook, ensure_ascii=False, indent=1), encoding='utf-8')
    (args.output / 'kernel-metadata.json').write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
