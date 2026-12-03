CXX := g++
CXXFLAGS := -O3 -march=native -std=c++17 -pthread -Wall -Wextra -fPIC -Iinclude

all: src/libomega_engine.so

src/libomega_engine.so: src/omega_engine.cpp include/omega_engine_abi.h
	$(CXX) $(CXXFLAGS) -shared src/omega_engine.cpp -o src/libomega_engine.so

test: all
	python3 -m unittest tests/test_h00_02_suite.py -v

bench: all
	python3 src/h00_02_e2e_benchmark.py
	python3 src/h00_02_scaling_and_model.py

clean:
	rm -f src/libomega_engine.so
	rm -rf src/__pycache__ tests/__pycache__

.PHONY: all test bench clean
