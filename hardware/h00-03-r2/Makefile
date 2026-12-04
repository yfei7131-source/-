CXX ?= g++
CXXFLAGS := -O3 -march=native -std=c++17 -Wall -Wextra -Werror -fPIC -shared -pthread

TARGET := src/libomega_engine_v2_r2.so
SRC := src/omega_engine_v2_r2.cpp
HDR := include/omega_engine_abi_v2_r2.h

.PHONY: all test audit verify clean

all: $(TARGET)

$(TARGET): $(SRC) $(HDR)
	$(CXX) $(CXXFLAGS) $(SRC) -o $(TARGET)

test: $(TARGET)
	python3 tests/test_h00_03_r2_suite.py

audit: $(TARGET)
	python3 src/r1_vs_r2_divergence_repro.py
	python3 src/cpp_standalone_audit.py

verify: $(TARGET)
	python3 src/verify_against_original_gen18.py --strict

clean:
	rm -f $(TARGET)
