"""Build the adaptive coach notebook from the locally retained v43 notebook."""

import argparse
import json
from pathlib import Path


def replace_once(source, old, new):
    if source.count(old) != 1:
        raise ValueError(f'Expected one occurrence of {old!r}')
    return source.replace(old, new, 1)


def revise_actor(source):
    source = replace_once(source, '        self.epoch += 1\n',
                          '        self.epoch += 1\n        self.coach_feedback = CoachFeedback()\n')
    source = replace_once(source, "        frame = Image.open(io.BytesIO(obs.image)).convert('RGB')\n",
                          "        frame = Image.open(io.BytesIO(obs.image)).convert('RGB')\n"
                          "        self.coach_feedback.observe(obs, frame, self.last_action)\n")
    source = replace_once(source, '        if self.coach_act and (self.frozen >= 3 or stagnant):\n',
                          '        if self.coach_act and not self.coach_feedback.action_is_current(\n'
                          '                self.coach_act, el, parse_program):\n'
                          "            self.coach_act = ''\n"
                          '        if self.coach_act and (self.frozen >= 3 or stagnant):\n')
    source = replace_once(source, "        time.sleep(max(0.0, pad - self.thought_s))\n",
                          "        if self.mode in ('act', 'coach-act', 'burst-skip') and self.coach_feedback.motion > 0.008:\n"
                          "            pad = min(pad, 0.14)\n"
                          "        time.sleep(max(0.0, pad - self.thought_s))\n")
    source = replace_once(source,
                          "        text.append(f'Screenshots: {ages + \", \" if ages else \"\"}and NOW (last).')\n",
                          "        outcomes = self.coach_feedback.request_plan(el)\n"
                          "        if outcomes:\n"
                          "            text.append('Inputs actually applied and subsequent visual change '\n"
                          "                        '(screen animation alone is not progress):\\n' + outcomes)\n"
                          "        text.append(f'Screenshots: {ages + \", \" if ages else \"\"}and NOW (last).')\n")
    return source


def revise_controller(source):
    source = replace_once(source, '    def _read_advice(self, out, el):\n',
                          '    def _read_advice(self, out, el):\n'
                          '        out = self.coach_feedback.current_advice(out, self.last_elapsed, parse_program)\n')
    return replace_once(source, '    def _ctrl_step(self, obs, tools, el, frame):\n',
                        '    def _ctrl_step(self, obs, tools, el, frame):\n'
                        '        self.coach_feedback.observe(obs, frame, self.last_action)\n')


def revise_backend(source):
    source = replace_once(source, "        if mode == 'line':\n            body['stop'] = ['\\n']\n",
                          "        if mode == 'line':\n"
                          "            body['stop'] = ['\\n']\n"
                          "        if mode == 'plan':\n"
                          "            body['chat_template_kwargs']['enable_thinking'] = True\n"
                          "            body['max_tokens'] = int(max_new) + 768\n")
    source = replace_once(source, '        with urllib.request.urlopen(req, timeout=timeout) as r:\n',
                          "        with urllib.request.urlopen(req, timeout=min(timeout, 18) if mode == 'plan' else timeout) as r:\n")
    return replace_once(source, "        out = (msg.get('content') or msg.get('reasoning_content') or '').strip()\n",
                        "        out = (msg.get('content') or '').strip()\n"
                        "        if mode == 'plan' and not re.search(r'(?im)^\\s*(SCREEN|RULES|PLAN)\\s*:', out):\n"
                        "            body['chat_template_kwargs']['enable_thinking'] = False\n"
                        "            body['max_tokens'] = int(max_new)\n"
                        "            thought = (msg.get('reasoning_content') or '')[-1800:].strip()\n"
                        "            if thought:\n"
                        "                body['messages'][-1]['content'][-1]['text'] += (\n"
                        "                    '\\nYour notes from this analysis:\\n' + thought\n"
                        "                    + '\\nNow reply using the requested format.')\n"
                        "            req = urllib.request.Request(f'{self.url}/v1/chat/completions',\n"
                        "                                         data=json.dumps(body).encode(),\n"
                        "                                         headers={'Content-Type': 'application/json'})\n"
                        "            with urllib.request.urlopen(req, timeout=min(timeout, 8)) as response:\n"
                        "                out = (json.loads(response.read())['choices'][0]['message'].get('content') or '').strip()\n")


def build(base, output, feedback, variant):
    notebook = json.loads((base / 'submission.ipynb').read_text(encoding='utf-8'))
    support = feedback.read_text(encoding='utf-8')
    edits = set()
    for cell in notebook['cells']:
        if cell['cell_type'] != 'code':
            continue
        source = ''.join(cell['source'])
        if 'class QwenAgent:' in source:
            source = support + '\n\n' + revise_actor(source)
            if variant == 'deliberate':
                source = replace_once(source, 'COACH_STALE_S = 12.0', 'COACH_STALE_S = 24.0')
            edits.add('actor')
        elif 'class ControllerAgent(QwenAgent):' in source:
            source = revise_controller(source)
            edits.add('controller')
        elif variant == 'deliberate' and 'class FlashNextBackend:' in source:
            source = revise_backend(source)
            edits.add('backend')
        else:
            continue
        cell.update(source=source.splitlines(keepends=True), execution_count=None, outputs=[])
    expected = {'actor', 'controller'} | ({'backend'} if variant == 'deliberate' else set())
    if edits != expected:
        raise ValueError(f'Unexpected notebook layout: {sorted(edits)}')

    metadata = json.loads((base / 'kernel-metadata.json').read_text(encoding='utf-8'))
    account = metadata['id'].split('/')[0]
    metadata['id'] = f'{account}/gga-v44-{variant}-coach'
    metadata['title'] = f'GGA v44 {variant} coach'
    if variant == 'deliberate':
        metadata['kernel_sources'] = [*metadata['kernel_sources'], 'local/gga-sglang-cache-builder']
    output.mkdir(parents=True, exist_ok=True)
    (output / 'submission.ipynb').write_text(json.dumps(notebook, ensure_ascii=False, indent=1), encoding='utf-8')
    (output / 'kernel-metadata.json').write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('base', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--variant', choices=('responsive', 'deliberate'), default='responsive')
    parser.add_argument('--feedback', type=Path,
                        default=Path(__file__).resolve().parents[1] / 'src/runtime/coach_feedback.py')
    args = parser.parse_args()
    build(args.base, args.output, args.feedback, args.variant)


if __name__ == '__main__':
    main()
