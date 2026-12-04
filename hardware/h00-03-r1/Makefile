CXX := g++
CXXFLAGS := -O3 -march=native -std=c++17 -pthread -Wall -Wextra -fPIC -Iinclude

all: src/libomega_engine_v2_r1.so

src/libomega_engine_v2_r1.so: src/omega_engine_v2_r1.cpp include/omega_engine_abi_v2_r1.h
	$(CXX) $(CXXFLAGS) -shared src/omega_engine_v2_r1.cpp -o src/libomega_engine_v2_r1.so

test: all
	python3 -m unittest tests/test_h00_03_r1_suite.py -v

audit: all
	python3 src/verify_against_original_gen18.py
	python3 src/cpp_standalone_audit.py

clean:
	rm -f src/libomega_engine_v2_r1.so
	rm -rf src/__pycache__ tests/__pycache__

.PHONY: all test audit clean
