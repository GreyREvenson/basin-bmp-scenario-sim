"""Generic statistics validation belongs outside formulation and input loading."""

def test_generic_statistics_validation_has_one_nonconfiguration_owner():
    from pathlib import Path
    package = Path(__file__).resolve().parents[1] / 'src' / 'basin_bmp_sim'
    assert (package / 'domain/statistics_validation.py').is_file()
    assert not (package / 'config/validation/statistics.py').exists()
    for folder in ('science', 'bmp_generation', 'bmp', 'domain'):
        assert (package / folder).is_dir(), folder
        for path in (package / folder).rglob('*.py'):
            assert 'basin_bmp_sim.config.validation.statistics' not in path.read_text(encoding='utf-8')
