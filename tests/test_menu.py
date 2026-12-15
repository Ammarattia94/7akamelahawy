import pytest
from hakam.render import menu, topic_menu


@pytest.mark.parametrize("key", topic_menu.GAMES)
def test_menu_routes_are_stable_and_visit_all_games(key):
    keys = topic_menu.GAMES
    starts = set()
    for episode in range(64):
        cues = menu.route(keys, key, episode)
        assert cues == menu.route(keys, key, episode)
        assert set(i for _, i in cues) == set(range(len(keys)))
        assert all(a < b for (a, _), (b, _) in zip(cues, cues[1:]))
        assert keys[cues[-1][1]] == key
        starts.add(cues[0][1])
    assert len(starts) == len(keys)


@pytest.mark.parametrize("index", range(6))
def test_both_columns_land_on_requested_row(index):
    keys = topic_menu.GAMES
    other = keys[::-1]
    routes = topic_menu.routes(keys, other, keys[index], other[index], index)
    assert [route[-1][1] for route in routes] == [index, index]
    assert routes[0][-1][0] < routes[1][0][0]
