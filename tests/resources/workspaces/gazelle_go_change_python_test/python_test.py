import sys

import pytest
import message_pb2


def test_greeting():
    assert message_pb2.Greeting(text="hello").text == "hello"


if __name__ == "__main__":
    sys.exit(pytest.main([__file__]))
