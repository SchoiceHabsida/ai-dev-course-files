import math

A = [3, 4]
B = [6, 8]
C = [4, -3]


def similarity(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    length_a = math.sqrt(sum(x * x for x in a))
    length_b = math.sqrt(sum(y * y for y in b))
    return dot / (length_a * length_b)


print("A and B:", similarity(A, B))
print("A and C:", similarity(A, C))
print("A and A:", similarity(A, A))
