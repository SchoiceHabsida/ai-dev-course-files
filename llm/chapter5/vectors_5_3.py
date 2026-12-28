import math


def similarity(a, b):
    if len(a) != len(b) or not a:
        raise ValueError("The vectors need the same size")
    dot = sum(x * y for x, y in zip(a, b))
    length_a = math.sqrt(sum(x * x for x in a))
    length_b = math.sqrt(sum(y * y for y in b))
    if length_a == 0 or length_b == 0:
        raise ValueError("A vector of zeros has no direction")
    return dot / (length_a * length_b)
