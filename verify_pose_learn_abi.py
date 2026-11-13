"""Check the native research ABI in a private process; no game or network calls."""
from pathlib import Path
import ctypes as c
import json
import shutil
import struct

ROOT = Path(__file__).resolve().parent
folder = ROOT / '_build/pose-learn-abi'
folder.mkdir(exist_ok=True)
target = folder / 'pose-test.dll'
shutil.copy2(ROOT / '_build/fd_pose_unlock-fixture.dll', target)
dll = c.CDLL(str(target))
crt = c.CDLL('ucrtbase')
crt.malloc.argtypes = [c.c_size_t]
crt.malloc.restype = c.c_void_p
crt.free.argtypes = [c.c_void_p]


class Array(c.Structure):
    _fields_ = [('data', c.c_void_p), ('num', c.c_int32), ('max', c.c_int32)]


Learn = c.CFUNCTYPE(None, c.c_void_p, c.c_int32, c.c_int32)
Keys = c.CFUNCTYPE(None, c.c_void_p, c.POINTER(Array))
Free = c.CFUNCTYPE(None, c.c_void_p)
calls, errors, allocations = [], [], set()
proxy_buffer = c.create_string_buffer(0x300)
proxy = c.addressof(proxy_buffer)


@Learn
def original_learn(actual_proxy, player_id, card_id):
    calls.append((actual_proxy, player_id, card_id))


@Keys
def original_keys(source, output):
    if source != proxy + 0xa0:
        errors.append('unexpected authoritative map')
    pointer = crt.malloc(8)
    if not pointer:
        errors.append('allocation failed')
        return
    allocations.add(pointer)
    c.memmove(pointer, (c.c_int32 * 2)(1, 2), 8)
    output.contents.data = pointer
    output.contents.num = output.contents.max = 2


@Free
def release(pointer):
    if pointer not in allocations:
        errors.append('unexpected free')
    else:
        allocations.remove(pointer)
    crt.free(pointer)


dll.fd_pose_test_configure.argtypes = [c.c_void_p] * 7
dll.fd_pose_test_configure(None, None, original_learn, None, original_keys, None, release)
nonce = b'offline-learn-abi-catalogue'
(folder / 'pose-request.txt').write_bytes(nonce)
(folder / 'pose-catalogue.bin').write_bytes(
    b'FDPCAT01' + struct.pack('<I', len(nonce)) + nonce + struct.pack('<I3i', 3, 1, 2, 3))
dll.fd_pose_test_catalogue_folder.argtypes = [c.c_wchar_p]
assert dll.fd_pose_test_catalogue_folder(str(folder)) == 1
dll.fd_pose_test_learn.argtypes = [c.c_void_p, c.c_int32, c.c_int32]
dll.fd_pose_test_count.argtypes = [c.c_uint]
dll.fd_pose_test_count.restype = c.c_uint64

# The player is deliberately outside the card catalogue. The third native
# argument is virtual card 3 and must never reach the original research call.
dll.fd_pose_test_learn(proxy, 424242, 3)
assert not calls and dll.fd_pose_test_count(2) == 1

# PlayerId 3 itself is a virtual card number. CardId 1 is genuinely owned:
# this catches accidentally checking the second native argument instead.
dll.fd_pose_test_learn(proxy, 3, 1)
assert calls == [(proxy, 3, 1)] and dll.fd_pose_test_count(2) == 1
assert not errors and not allocations, (errors, allocations)
report = {'passed': True, 'blocked_virtual_card_from_card_argument': True,
          'genuine_card_forwarded_with_original_arguments': True,
          'game_accessed': False, 'network_accessed': False}
(ROOT / '_build/pose-learn-abi-verification.json').write_text(
    json.dumps(report, indent=2) + '\n', encoding='utf-8')
print('PASS: virtual-card research blocked by CardId; genuine research preserves PlayerId and CardId')
