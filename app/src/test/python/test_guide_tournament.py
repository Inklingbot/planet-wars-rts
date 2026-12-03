"""Scheduling/accounting/resume invariants, independent of bot strategy implementations."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[4]
SPEC = importlib.util.spec_from_file_location('guide_tournament', ROOT / 'tools/guide_tournament.py')
tournament = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(tournament)


class GuideTournamentTest(unittest.TestCase):
    def manifest(self):
        roster = [f'jvm:bot{i:02}' for i in range(60)]
        import itertools
        return dict(roster=roster, pairings=list(map(list, itertools.combinations(roster, 2))), seeds=list(range(5)))

    def test_full_schedule_has_balanced_seats_and_no_self_play(self):
        manifest = self.manifest()
        games = list(tournament.games(manifest))
        self.assertEqual(len(manifest['pairings']), 1770)
        self.assertEqual(len(games), 17700)
        self.assertEqual(len({g['id'] for g in games}), 17700)
        for pair in range(1770):
            pair_games = list(tournament.games(manifest, pair))
            self.assertEqual(len(pair_games), 10)
            for a, b in zip(pair_games[::2], pair_games[1::2]):
                self.assertEqual(a['seed'], b['seed'])
                self.assertEqual((a['p1'], a['p2']), (b['p2'], b['p1']))
                self.assertNotEqual(a['p1'], a['p2'])
        self.assertTrue(all(sum(name in (g['p1'], g['p2']) for g in games) == 590 for name in manifest['roster']))

    def test_shards_cover_schedule_once_even_with_more_shards_than_pairs(self):
        pairs = tournament.select_pairs('0,2-5', 8)
        for count in (1, 3, 16):
            buckets = [{p for p in pairs if p % count == shard} for shard in range(count)]
            self.assertEqual(set.union(*buckets), pairs)
            self.assertEqual(sum(map(len, buckets)), len(pairs))
        for invalid in ('-1', '8', '5-2', ''):
            with self.assertRaises(ValueError):
                tournament.select_pairs(invalid, 8)

    def test_mismatched_or_unfinished_results_are_never_resume_candidates(self):
        game = next(tournament.games(self.manifest()))
        result = dict(game=game, manifestHash='abc', status='completed', winner=None)
        tournament.valid_result(result, game, 'abc')
        for field, value in [('manifestHash', 'other'), ('game', {}), ('status', 'infra_error'), ('winner', 'unknown')]:
            broken = dict(result, **{field: value})
            with self.assertRaises(ValueError):
                tournament.valid_result(broken, game, 'abc')
        with self.assertRaises(ValueError):
            tournament.valid_result(dict(result, status='forfeit'), game, 'abc')

    def test_aggregate_scores_draws_and_forfeits_and_reports_missing(self):
        manifest = self.manifest()
        manifest['roster'] = manifest['roster'][:2]
        manifest['pairings'] = manifest['pairings'][:1]
        manifest['seeds'] = [1, 2]
        checksum = tournament.digest(tournament.canonical(manifest))
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            tournament.atomic_json(root / 'manifest.json', dict(manifest=manifest, sha256=checksum))
            games = list(tournament.games(manifest))
            for i, game in enumerate(games[:2]):
                directory = root / 'games' / game['id']
                directory.mkdir(parents=True)
                result = dict(game=game, manifestHash=checksum, status='completed', winner=None)
                if i == 1:
                    result.update(status='forfeit', winner=manifest['roster'][0], faultPlayer=manifest['roster'][1])
                tournament.atomic_json(directory / 'result.json', result)
            tournament.aggregate(SimpleNamespace(directory=root))
            summary = tournament.load(root / 'summary.json')
            self.assertEqual((summary['completed'], summary['remaining']), (2, 2))
            self.assertEqual(summary['standings'][0]['points'], 1.5)
            self.assertEqual(summary['standings'][1]['points'], 0.5)
            self.assertEqual(summary['standings'][1]['forfeits'], 1)
            self.assertEqual(summary['missingPairs'], [0])

    def test_manifest_tampering_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            tournament.atomic_json(root / 'manifest.json', dict(manifest=self.manifest(), sha256='wrong'))
            with self.assertRaises(ValueError):
                tournament.read_manifest(root)


if __name__ == '__main__':
    unittest.main()
