"""Tests for the Lidarr connector keeping only the fields it needs."""

import copy
from unittest.mock import patch

from prometheus_client import REGISTRY

from scraparr.connectors.lidarr import Module


def _release(title, album_type, monitored, percent, extra=True):
    """Build an album as Lidarr returns it, with bulky fields when extra is set."""
    release = {
        'id': hash(title) % 1000,
        'title': title,
        'albumType': album_type,
        'monitored': monitored,
        'statistics': None if percent is None else {
            'percentOfTracks': percent, 'trackCount': 10, 'sizeOnDisk': 123,
        },
    }
    if extra:
        release['releases'] = [{'media': [{'mediumNumber': n} for n in range(5)]}] * 20
        release['links'] = [{'url': 'https://example.org'}] * 10
    return release


def _track_file(quality):
    return {
        'path': '/music/a/b.flac',
        'size': 1,
        'quality': {'quality': {'id': 1, 'name': quality}, 'revision': {'version': 1}},
    }


ARTIST = {
    'id': 7,
    'artistName': 'Test Artist',
    'cleanName': 'testartist',
    'rootFolderPath': '/music',
    'status': 'continuing',
    'monitored': True,
    'statistics': {'albumCount': 3, 'trackCount': 30, 'sizeOnDisk': 999},
}

RELEASES = [
    _release('Complete', 'Album', True, 100),
    _release('Partial', 'EP', True, 40),
    _release('Unwanted', 'Single', False, 0),
    _release('No stats', 'Album', True, None),
]

TRACK_FILES = [_track_file('FLAC'), _track_file('FLAC'), _track_file('MP3-320')]


def _lidarr_samples():
    """Every lidarr_* sample currently in the registry, keyed by name and labels."""
    samples = {}
    for metric in REGISTRY.collect():
        for sample in metric.samples:
            if sample.name.startswith('lidarr_') and 'scrape' not in sample.name:
                key = (sample.name, tuple(sorted(sample.labels.items())))
                samples[key] = sample.value
    return samples


def _module():
    return Module({
        'url': 'http://test', 'api_key': 'key', 'api_version': 'v1',
        'alias': 'test_lidarr', 'detailed': True,
    })


class TestSlimFields:

    def test_slim_release_keeps_only_used_fields(self):
        slim = Module._slim_release(_release('X', 'Album', True, 50))
        assert slim == {
            'title': 'X', 'albumType': 'Album', 'monitored': True,
            'statistics': {'percentOfTracks': 50},
        }

    def test_slim_release_without_statistics(self):
        assert Module._slim_release(_release('X', 'EP', False, None))['statistics'] is None

    def test_slim_track_file_keeps_quality_name(self):
        assert Module._slim_track_file(_track_file('FLAC')) == {
            'quality': {'quality': {'name': 'FLAC'}}
        }


class TestGetArtists:

    @patch.object(Module, 'get')
    def test_attaches_slim_releases_and_files(self, mock_get):
        responses = {
            '/artist': [copy.deepcopy(ARTIST)],
            '/album?artistId=7': copy.deepcopy(RELEASES),
            '/trackfile?artistId=7': copy.deepcopy(TRACK_FILES),
        }
        mock_get.side_effect = responses.__getitem__

        artists = _module().get_artists()

        assert [r['title'] for r in artists[0]['releases']] == [
            'Complete', 'Partial', 'Unwanted', 'No stats'
        ]
        assert all('releases' not in r for r in artists[0]['releases'])
        assert [f['quality']['quality']['name'] for f in artists[0]['trackFiles']] == [
            'FLAC', 'FLAC', 'MP3-320'
        ]

    @patch.object(Module, 'get')
    def test_failed_album_request_gives_no_releases(self, mock_get):
        mock_get.side_effect = lambda p: [copy.deepcopy(ARTIST)] if p == '/artist' else {}
        artists = _module().get_artists()
        assert artists[0]['releases'] == []
        assert artists[0]['trackFiles'] == []


class TestMetricsUnchanged:

    def test_slim_data_gives_the_same_metrics_as_raw_data(self):
        module = _module()

        raw = copy.deepcopy(ARTIST)
        raw['releases'] = copy.deepcopy(RELEASES)
        raw['trackFiles'] = copy.deepcopy(TRACK_FILES)
        module.clear()
        module.analyse_artists([raw])
        from_raw = _lidarr_samples()

        slim = copy.deepcopy(ARTIST)
        slim['releases'] = [Module._slim_release(r) for r in RELEASES]
        slim['trackFiles'] = [Module._slim_track_file(f) for f in TRACK_FILES]
        module.clear()
        module.analyse_artists([slim])
        from_slim = _lidarr_samples()

        assert from_raw
        assert from_slim == from_raw
