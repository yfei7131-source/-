CXX := g++
CXXFLAGS := -O3 -march=native -std=c++17 -pthread -Wall -Wextra -fPIC -Iinclude

all: src/libomega_engine_v2.so

src/libomega_engine_v2.so: src/omega_engine_v2.cpp include/omega_engine_abi_v2.h
	$(CXX) $(CXXFLAGS) -shared src/omega_engine_v2.cpp -o src/libomega_engine_v2.so

test: all
	python3 -m unittest tests/test_h00_03_suite.py -v

bench: all
	python3 src/h00_03_verify_and_bench.py

clean:
	rm -f src/libomega_engine_v2.so
	rm -rf src/__pycache__ tests/__pycache__

.PHONY: all test bench clean
