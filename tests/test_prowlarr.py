"""Tests for the Prowlarr health check."""

from scraparr.connectors.prowlarr import check_health


def indexers():
    return [{"name": "Alpha"}, {"name": "Beta"}]


def status_notification(message):
    return {"source": "IndexerStatusCheck", "type": "warning", "message": message}


class TestCheckHealth:

    def test_named_indexers_get_the_status(self):
        res = indexers()
        check_health([status_notification("Indexers unavailable due to failures: Beta")], res)
        assert res == [{"name": "Alpha"}, {"name": "Beta", "status": "unavailable"}]

    def test_all_indexers_unavailable_has_no_list(self):
        """Prowlarr lists no names when every indexer is unavailable; this must not raise."""
        res = indexers()
        res[0]["status"] = "disabled"  # set earlier from /indexerstatus
        check_health([status_notification("All indexers are unavailable due to failures")], res)
        assert res == [{"name": "Alpha", "status": "disabled"}, {"name": "Beta"}]

    def test_other_health_sources_are_ignored(self):
        res = indexers()
        check_health([{"source": "UpdateCheck", "message": "New update is available"}], res)
        assert res == indexers()
