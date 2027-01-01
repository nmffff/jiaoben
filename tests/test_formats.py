from gva.player import check_playback
from scripts.playback_fixtures import generate


def test_formats(tmp_path):
    clips = tmp_path / "视频"
    generate(clips)
    for path in sorted(clips.iterdir()):
        data = check_playback(path)
        assert data["frames"] == 40 and abs(data["last"] - 1.56) < 0.001
