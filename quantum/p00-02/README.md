# PROJECT Ω-Q P00-02
Status: exploratory CPU experiment; no new scientific result or physical quantum hardware.

Hypothesis: for a product initial state and a specified single-qubit Z observable, removing unitary gates outside its backward causal cone preserves the expectation. In the Heisenberg picture, an operator with support S commutes with a gate acting on disjoint support, so conjugation cancels that gate. Retain all intersecting gates, expand support, and evaluate on the initial product state. This is a known technique, not a new primitive.

Run: `OPENBLAS_NUM_THREADS=1 python experiment.py` (Python, NumPy). 60 circuits: 6/9/12 qubits, 4 layers, 10 seeds, local blocks of 3 vs mixed links. Each timing is median of 3 runs; reduced path includes cone construction. The mixed generator pairs entries of two independent permutations, skips self-links, and can reuse qubits in one layer; these are sequential gates, not disjoint hardware layers. Timings exclude generation, startup and CSV writing. The full and reduced paths share the same statevector kernel, so this is not an independent oracle. No noise, arbitrary initial entanglement, mid-circuit measurement, strong external baseline, peak memory measurement, or QPU experiment. All 60 errors below 1e-10; maximum 5.55e-16. See run.log and results.csv.

Prior art: Markov and Shi, https://doi.org/10.1137/050644756 ; MQT DDSIM https://github.com/munich-quantum-toolkit/ddsim ; circuit cutting https://doi.org/10.1038/s41534-021-00390-6 .

Next: add independent oracle, fully connected negative controls, multiple/nonlocal observables, entangled initial state rejection, and cost-based routing with held-out distributions against optimized classical baselines. Preserve Ω Gen-14/15 as separate AI research baseline; no hardware route freeze.
