from auth import check_password, hash_password


def test_right_password():
    hashed = hash_password("tea and cake")
    assert check_password("tea and cake", hashed)


def test_wrong_password():
    hashed = hash_password("tea and cake")
    assert not check_password("Tea and cake", hashed)


def test_two_hashes_differ():
    first = hash_password("tea and cake")
    second = hash_password("tea and cake")
    assert first != second


def test_text_that_is_no_hash():
    assert not check_password("tea and cake", "this is no hash")
