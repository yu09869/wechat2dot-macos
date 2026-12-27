"""Exercise either the stock transport or the opt-in compatibility patch, offline."""
import ssl
import unittest
from unittest.mock import Mock
from wechat_dot_bridge.net_transport import _DeadlineStream, NetworkFailure


class CallbackTest(unittest.TestCase):
    header = b"POST /example HTTP/1.1\r\nContent-Length: 3\r\n\r\n"

    def stream(self, proxy=1234, hostname="connectors.api.openai.com"):
        return _DeadlineStream(Mock(spec=ssl.SSLSocket), Mock(proxy_port=proxy, hostname=hostname))

    def test_only_targeted_proxy_calls(self):
        for stream in (self.stream(proxy=None), self.stream(hostname="example.org")):
            stream.write(self.header)
            stream.sock.sendall.assert_called_once_with(self.header)

    def test_bytes_and_boundaries(self):
        stream = self.stream()
        stream.write(self.header)
        stream.write(b"abc")
        calls = stream.sock.sendall.call_args_list
        self.assertEqual(b"".join(c.args[0] for c in calls), self.header + b"abc")
        self.assertEqual(len(calls), 1 if hasattr(stream, "_callback_header") else 2)

    def test_patch_rejects_mismatch(self):
        stream = self.stream()
        if not hasattr(stream, "_callback_header"):
            self.skipTest("stock transport")
        stream.write(self.header)
        with self.assertRaises(NetworkFailure):
            stream.write(b"too-long")
        stream.sock.sendall.assert_not_called()


if __name__ == "__main__":
    unittest.main()
