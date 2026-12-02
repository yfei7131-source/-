"""P00 CPU-only semantic probes. No physical QPU or speedup claim."""
import math
import unittest


def expectation_z(state):
    return abs(state[0])**2 - abs(state[1])**2


def hadamard(state):
    a, b = state
    return ((a+b)/math.sqrt(2), (a-b)/math.sqrt(2))


def cnot(state):
    return (state[0], state[1], state[3], state[2])


def kron(a, b):
    return tuple(x*y for x in a for y in b)


def marginal_z(state, first=True):
    return sum((1 if not (i & (2 if first else 1)) else -1)*abs(x)**2 for i,x in enumerate(state))


def zz(state):
    return sum((1 if i in (0,3) else -1)*abs(x)**2 for i,x in enumerate(state))


class Semantics(unittest.TestCase):
    def test_probability_key_loses_phase(self):
        plus, minus = hadamard((1,0)), hadamard((0,1))
        self.assertEqual(tuple(abs(x)**2 for x in plus), tuple(abs(x)**2 for x in minus))
        self.assertAlmostEqual(expectation_z(hadamard(plus)), 1)
        self.assertAlmostEqual(expectation_z(hadamard(minus)), -1)

    def test_disjoint_product(self):
        a, b = hadamard((1,0)), (0,1)
        self.assertAlmostEqual(zz(kron(a,b)), expectation_z(a)*expectation_z(b))

    def test_entanglement_breaks_independent_marginals(self):
        bell = cnot(kron(hadamard((1,0)), (1,0)))
        self.assertAlmostEqual(marginal_z(bell), 0)
        self.assertAlmostEqual(marginal_z(bell,False), 0)
        self.assertAlmostEqual(zz(bell), 1)
        self.assertNotAlmostEqual(zz(bell), marginal_z(bell)*marginal_z(bell,False))

    def test_global_phase_invariant(self):
        a = hadamard((1,0))
        self.assertAlmostEqual(expectation_z(hadamard(a)), expectation_z(hadamard(tuple(1j*x for x in a))))

if __name__ == '__main__':
    unittest.main(verbosity=2)
