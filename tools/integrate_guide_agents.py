"""Regenerate the selected working copies from unchanged, pinned vendor sources."""
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'app/src/main'


def slug(value):
    return re.sub('[^a-z0-9_]', '_', value.lower())


def adapt_optimized_rhea(text):
    text = text.replace('import games.planetwars.agents.evo.GameStateWrapper',
                        'import games.planetwars.agents.guide.rhea.RheaRollout')
    text = text.replace('import kotlin.math.roundToInt\n', '')
    text = text.replace('    private var bestSolution: FloatArray? = null',
                        '    internal var bestSolution: FloatArray? = null\n        private set')
    text = text.replace('    private var mutationRate: Double = initialMutationRate',
                        '    internal var mutationRate: Double = initialMutationRate\n        private set')
    text = text.replace('    private val epsilon = 1e-7f', '''    private val epsilon = 1e-7f
    internal var random: Random = Random.Default

    init {
        require(sequenceLength > 0)
        require(populationSize >= 2)
        require(generations >= 0)
        require(eliteCount in 1..populationSize)
        require(initialMutationRate in 0.0..1.0)
    }

    override fun prepareToPlayAs(player: Player, params: GameParams, opponent: String?): String {
        bestSolution = null
        mutationRate = initialMutationRate
        return super.prepareToPlayAs(player, params, opponent)
    }''')
    text = text.replace('        val floatLength = sequenceLength * 2\n\n', '')
    text = text.replace('        var topScore = evaluateFloatSequence(bestSolution!!, gameState.deepCopy())\n', '')
    text = text.replace('            topScore = sorted.first().second\n', '')
    text, replacements = re.subn(r'        // Decode the best solution into an action\n.*?'
                                 r'        return Action\(player, source.id, target.id, ships\)',
                                 '''        bestSolution = topSolution.copyOf()
        return RheaRollout.decode(gameState, player, topSolution[0], topSolution[1])''',
                                 text, count=1, flags=re.S)
    if replacements != 1:
        raise ValueError('Pinned optimized-rhea action block changed')
    text = text.replace('Random.nextFloat()', 'random.nextFloat()')
    text = text.replace('Random.nextDouble()', 'random.nextDouble()')
    text = text.replace('.random()', '.random(random)')
    text = text.replace('        val wrapper = GameStateWrapper(state, GameParams(), player)\n', '')
    text = text.replace('    private fun evaluateFloatSequence(', '    internal fun evaluateFloatSequence(')
    return text.replace('wrapper.runForwardModel(seq)', 'RheaRollout.score(state, params, player, seq)')


def main():
    sources = json.loads((ROOT / 'third_party/guide_agents/sources.json').read_text())
    catalog = []
    inactive = {'rhea3-inactive', 'aliniko-rhea-inactive', 'likang-rhea-inactive', 'deep-q'}
    existing = {'shared-random', 'careful-partial', 'python-random', 'greedy', 'python-greedy', 'one-trick', 'simple-evo'}
    python_agents = {'aggressive', 'better-greedy', 'careful-greedy', 'armada', 'passive', 'policies', 'genetic', 'python-titan'}
    for source in sources:
        if 'error' in source:
            continue
        path = Path(source['path'])
        label = source['label']
        owner = source['repo'].split('/')[0]
        record = dict(source)
        if path.suffix not in ('.kt', '.java', '.py'):
            continue
        if label in existing:
            record['status'] = 'already-present'
            catalog.append(record)
            continue
        if label in inactive:
            record['status'] = 'inactive-source' if label != 'deep-q' else 'unused-deep-network'
            catalog.append(record)
            continue
        text = (ROOT / source['local']).read_text(encoding='utf-8-sig')
        header = f'Imported from {source["repo"]}@{source["commit"]}; original: {source["local"]}'
        if path.suffix in ('.kt', '.java'):
            group = slug(label)
            if owner == 'Roch-16':
                group = 'choco'
                if path.name == 'IRaceEvaluator.kt':
                    continue
            elif owner == 'georgezzyang':
                group = 'george'
            elif '/rl/' in source['path']:
                group = 'rl'
            elif label in ('adaptive', 'tunable', 'self-tuning'):
                group = 'adaptive'
            elif path.name == 'ForwardModelAdapter.kt':
                group = 'adapter'
            package = f'games.planetwars.agents.imported.{slug(owner)}.{group}'
            text = re.sub(r'^package [^\r\n;]+;?', 'package ' + package + (';' if path.suffix == '.java' else ''), text, count=1, flags=re.M)
            if owner == 'Roch-16':
                text = text.replace('games.planetwars.agents.choco.', package + '.')
            if label == 'xai-rhea':
                text = text.replace('games.planetwars.agents.hybrid.GameStateWrapper', 'games.planetwars.agents.imported.xai2.hybrid_greedy.GameStateWrapper')
            extra_imports = {
                'dynamic-rhea': 'games.planetwars.agents.imported.aerika007.optimized_rhea.RHEAAgent',
                'advanced-evo': 'games.planetwars.agents.evo.GameStateWrapper',
                'full-smarter': 'games.planetwars.agents.imported.xai2.smarter4.GameStateWrapper',
                'full-smarter4': 'games.planetwars.agents.imported.xai2.smarter4.GameStateWrapper',
                'smarter': 'games.planetwars.agents.random.CarefulRandomAgent',
                'smarter3': 'games.planetwars.agents.imported.xai2.smarter.SmarterAgent',
            }
            if label in extra_imports:
                text = text.replace('package ' + package, 'package ' + package + '\n\nimport ' + extra_imports[label], 1)
            # RHEAAgent1 and RHEAAgent4 use the shared upstream evo wrapper.
            if owner == 'ammarlakho' and path.name != 'ForwardModelAdapter.kt':
                text = text.replace('import games.planetwars.core.*', 'import games.planetwars.core.*\nimport games.planetwars.agents.imported.ammarlakho.adapter.ForwardModelAdapter')
                text = text.replace('import games.planetwars.core.ForwardModelAdapter', 'import games.planetwars.agents.imported.ammarlakho.adapter.ForwardModelAdapter')
            if label == 'minimax':
                # The upstream extension intentionally throws. Use its adapter's real state.
                text = text[:text.index('// Extension function to get internal state')]
                text = text.replace('adapter.getInternalState()', 'adapter.getGameState()')
            if path.name == 'ForwardModelAdapter.kt':
                text = text.replace('import games.planetwars.agents.AbstractGameState', 'import games.planetwars.core.*\nimport games.planetwars.agents.AbstractGameState')
            if label == 'optimized-rhea':
                text = adapt_optimized_rhea(text)
            # Java cannot call Kotlin's default constructor argument after a callback was added.
            if path.suffix == '.java':
                text = text.replace('new ForwardModel(sim, getParams())', 'new ForwardModel(sim, getParams(), null)')
                text = text.replace('import games.planetwars.agents.Action;', 'import competition_entry.GreedyHeuristicAgent;\nimport games.planetwars.agents.Action;')
            target = BASE / ('java' if path.suffix == '.java' else 'kotlin') / Path(*package.split('.')) / path.name
            text = '// ' + header + '\n' + text
            clean = re.sub(r'/\*.*?\*/|//[^\n]*', '', text, flags=re.S)
            classes = re.findall(r'(?:class|interface)\s+(\w+)[^{]*?(?::|extends)\s*(?:PlanetWarsPlayer|PartialObservationPlayer|PartialObservationAgent)\b', clean)
            if label == 'tunable':
                classes = ['TunableHeuristicAgent']
            record.update(package=package, classes=[package + '.' + c for c in classes], status='integrated')
        elif owner == 'Kanika-Vashisht':
            relative = source['path'].split('/python/rhea_agent/')[1]
            target = BASE / 'python/agents/imported/kanika' / relative
            text = '# ' + header + '\n' + text.replace('from rhea_agent.', 'from agents.imported.kanika.')
            record.update(status='integrated', module='agents.imported.kanika.' + relative[:-3].replace('/', '.'))
        elif label in python_agents:
            target = BASE / 'python/agents/imported' / slug(owner) / path.name
            if label == 'python-titan':
                text = text.replace('int(src_planet.n_ships*0.5), int(src_planet.n_ships*0.25)',
                                    'src_planet.n_ships*0.5, src_planet.n_ships*0.25')
            if label == 'policies':
                # Exclude the unaudited policy from the shared working module.
                selection = json.loads((ROOT / 'tools/guide-agent-selection.json').read_text())
                if 'FocusPolicy' not in selection['python']:
                    text = re.sub(r'^class FocusPolicy\(gym_policy\):.*?(?=^class DefensivePolicy)',
                                  '', text, flags=re.M | re.S)
                # Fleet objects have a destination, not an id. Use actual incoming ships.
                text = text.replace("if p['transporter'] and p['owner'] != player_int:\n                threats[p['transporter']['id']] += p['numShips']",
                                    "t = p.get('transporter')\n            if t and t['owner'] != player_int and t['destinationIndex'] in threats:\n                threats[t['destinationIndex']] += t['numShips']")
                text = text.replace("source_planet = max([p for p in owned_planets if p['id'] != target_planet], key=lambda p: p['numShips'])",
                                    "donors = [p for p in owned_planets if p['id'] != target_planet]\n        if not donors:\n            return Action.do_nothing()\n        source_planet = max(donors, key=lambda p: p['numShips'])")
            text = '# ' + header + '\n' + text
            record.update(status='integrated', module=f'agents.imported.{slug(owner)}.{path.stem}')
        else:
            record['status'] = 'optional-neural-source' if owner in ('Priwinn', 'josephsarafidis', 'JonoVincent-PrOAI') else 'support-source'
            catalog.append(record)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding='utf-8')
        record['integrated_path'] = str(target.relative_to(ROOT)).replace('\\', '/')
        catalog.append(record)
    output = ROOT / 'third_party/guide_agents/catalog.json'
    output.write_text(json.dumps(catalog, indent=2) + '\n', encoding='utf-8')
    entries = [(r['label'] if r['label'] != 'support' else 'aerika-partial-smarter', c)
               for r in catalog for c in r.get('classes', [])]
    entries += [
        ('do-nothing', 'games.planetwars.agents.DoNothingAgent'),
        ('pure-random', 'games.planetwars.agents.random.PureRandomAgent'),
        ('careful-random', 'games.planetwars.agents.random.CarefulRandomAgent'),
        ('better-random', 'games.planetwars.agents.random.BetterRandomAgent'),
        ('partial-pure-random', 'games.planetwars.agents.random.PartialObservationPureRandomAgent'),
        ('partial-better-random', 'games.planetwars.agents.random.PartialObservationBetterRandomAgent'),
        ('careful-partial', 'competition_entry.CarefulPartialAgent'),
        ('slow-random', 'games.planetwars.agents.random.SlowRandomAgent'),
        ('heavy-random', 'games.planetwars.agents.random.HeavyRandomAgent'),
        ('greedy', 'competition_entry.GreedyHeuristicAgent'),
        ('simple-evo', 'games.planetwars.agents.evo.SimpleEvoAgent'),
    ]
    selection = json.loads((ROOT / 'tools/guide-agent-selection.json').read_text())
    entries = [(key, value) for key, value in entries if key in selection['jvm']]
    lines = '\n'.join(f'        "{key}" to "{value}",' for key, value in sorted(entries))
    registry = BASE / 'kotlin/games/planetwars/agents/guide/GuideAgentClasses.kt'
    registry.parent.mkdir(parents=True, exist_ok=True)
    registry.write_text('// Generated by tools/integrate_guide_agents.py\n'
                        'package games.planetwars.agents.guide\n\n'
                        'internal val guideAgentClasses = linkedMapOf(\n' + lines + '\n)\n', encoding='utf-8')
    print('Integrated', sum(r['status'] == 'integrated' for r in catalog), 'source files')


if __name__ == '__main__':
    main()
