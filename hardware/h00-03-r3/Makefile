CXX ?= g++
CXXFLAGS := -O3 -march=native -std=c++17 -Wall -Wextra -Werror -fPIC -shared -pthread
ASAN_FLAGS := -O1 -g -std=c++17 -Wall -Wextra -Werror -fsanitize=address,undefined -fno-omit-frame-pointer -pthread

TARGET := src/libomega_engine_v2_r2.so
ASAN_BIN := tests/test_ckpt_security_asan
SRC := src/omega_engine_v2_r2.cpp
HDR := include/omega_engine_abi_v2_r2.h

.PHONY: all asan test verify clean

all: $(TARGET)

$(TARGET): $(SRC) $(HDR)
	$(CXX) $(CXXFLAGS) $(SRC) -o $(TARGET)

asan: $(SRC) $(HDR) tests/test_ckpt_security_asan.cpp
	$(CXX) $(ASAN_FLAGS) $(SRC) tests/test_ckpt_security_asan.cpp -o $(ASAN_BIN)
	./$(ASAN_BIN)

test: $(TARGET) asan
	python3 tests/test_h00_03_r3_suite.py

verify: $(TARGET)
	python3 src/verify_against_original_gen18.py --strict

clean:
	rm -f $(TARGET) $(ASAN_BIN)
