from deep_research import config


def test_defaults_work_without_local_files():
    cfg = config.load_config()
    models = config.load_models()
    assert all(profile["model"] in models for profile in cfg["profiles"].values())


def test_local_settings_override_only_what_they_name():
    default = config.load_config()
    (config.CONFIG_DIR / "research.toml").write_text(
        '[profiles.day]\nserver_args = ["--threads", "4"]\n[budgets.mine]\nrounds = 1\n'
    )
    cfg = config.load_config()
    day = default["profiles"]["day"] | {"server_args": ["--threads", "4"]}
    assert cfg["profiles"]["day"] == day
    assert cfg["profiles"]["deep"] == default["profiles"]["deep"]
    assert cfg["budgets"] == default["budgets"] | {"mine": {"rounds": 1}}


def test_local_models_extend_the_catalogue():
    default = config.load_models()
    (config.CONFIG_DIR / "models.toml").write_text('[models.mine]\nfile = "mine.gguf"\n')
    assert config.load_models() == default | {"mine": {"file": "mine.gguf"}}
    assert config.model_path("mine").name == "mine.gguf"
