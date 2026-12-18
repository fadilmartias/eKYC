from app.domain.cv import Cv, clean_cv


def test_phone_becomes_digits_with_country_code() -> None:
    assert clean_cv(Cv(phone="0812-3456-7890")).phone == "6281234567890"
    assert clean_cv(Cv(phone="+62 812 3456 7890")).phone == "6281234567890"
    assert clean_cv(Cv(phone="12-15")).phone is None


def test_social_handles_are_reduced_to_usernames_and_unknown_platforms_dropped() -> None:
    cv = Cv(
        social_media={
            "GitHub": "https://github.com/lala/",
            "ig": "@lala.id",
            "Twitter": "lala",
            "myspace": "lala",  # not one of the supported platforms
            "tiktok": "not a handle!",
        }
    )
    assert clean_cv(cv).social_media == {"github": "lala", "instagram": "lala.id", "x": "lala"}
