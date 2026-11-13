"""Focused dynamic-directory and request-isolation checks in a private process."""
from pathlib import Path
import ctypes as c
import json
import shutil
import struct

ROOT = Path(__file__).resolve().parent
folder = ROOT / '_build/pose-runtime-catalogue'
folder.mkdir(exist_ok=True)
shutil.copy2(ROOT / '_build/fd_pose_unlock-fixture.dll', folder / 'pose-test.dll')
dll = c.CDLL(str(folder / 'pose-test.dll'))
crt = c.CDLL('ucrtbase')
crt.realloc.argtypes = [c.c_void_p, c.c_size_t]
crt.realloc.restype = c.c_void_p
crt.free.argtypes = [c.c_void_p]


class Array(c.Structure):
    _fields_ = [('data', c.c_void_p), ('num', c.c_int32), ('max', c.c_int32)]


class OwnedInfo(c.Structure):
    _fields_ = [('all', Array), ('learn', c.c_ubyte * 80), ('owned', Array), ('unread', Array)]


Owned = c.CFUNCTYPE(c.c_void_p, c.c_void_p, c.c_void_p)
Client = c.CFUNCTYPE(None, c.c_void_p, c.c_void_p, c.c_void_p)
Learn = c.CFUNCTYPE(None, c.c_void_p, c.c_int32, c.c_int32)
Read = c.CFUNCTYPE(c.c_int32, c.c_void_p, c.c_int32)
Keys = c.CFUNCTYPE(None, c.c_void_p, c.POINTER(Array))
Resize = c.CFUNCTYPE(None, c.POINTER(c.c_void_p), c.c_int32, c.c_int32, c.c_uint64, c.c_uint32)
Free = c.CFUNCTYPE(None, c.c_void_p)
allocations, errors, calls = set(), [], []
real_keys = [1, 2]
invalid_keys = False
empty_original_owned = False


@Resize
def resize(pointer, previous, count, size, alignment):
    old = pointer[0]
    if old:
        allocations.remove(old)
    new = crt.realloc(old, count * size)
    if count and not new:
        errors.append('allocation failed')
    if new:
        allocations.add(new)
    pointer[0] = new


@Free
def release(pointer):
    if pointer:
        allocations.remove(pointer)
        crt.free(pointer)


def fill(array, ids):
    resize(c.cast(c.pointer(array), c.POINTER(c.c_void_p)), array.max, len(ids), 4, 4)
    array.num = array.max = len(ids)
    if ids:
        c.memmove(array.data, struct.pack('<' + 'i' * len(ids), *ids), len(ids) * 4)


def values(array):
    return list((c.c_int32 * array.num).from_address(array.data)) if array.num else []


def clear(array):
    release(array.data)
    array.data = None
    array.num = array.max = 0


@Owned
def original_owned(proxy, output):
    row = c.cast(output, c.POINTER(OwnedInfo)).contents
    fill(row.all, [] if empty_original_owned else [1, 2, 99999])
    fill(row.owned, [] if empty_original_owned else [1])
    fill(row.unread, [2])
    for i in range(80):
        row.learn[i] = (i * 3 + 7) % 256
    return output


@Client
def original_client(proxy, frame, output):
    fill(c.cast(output, c.POINTER(Array)).contents, [])


@Learn
def original_learn(proxy, player_id, card_id):
    calls.append(('learn', player_id, card_id))


@Read
def original_read(proxy, card_id):
    calls.append(('read', card_id))
    return 17


@Keys
def original_keys(source, output):
    if invalid_keys:
        output.contents.data = None
        output.contents.num = -1
        output.contents.max = 0
    else:
        fill(output.contents, real_keys)


dll.fd_pose_test_configure.argtypes = [c.c_void_p] * 7
dll.fd_pose_test_configure(original_owned, original_client, original_learn, original_read,
                           original_keys, resize, release)
dll.fd_pose_test_catalogue_folder.argtypes = [c.c_wchar_p]
dll.fd_pose_test_catalogue_folder.restype = c.c_int
dll.fd_pose_test_owned.argtypes = dll.fd_pose_test_client.argtypes = [c.c_void_p] * 2
dll.fd_pose_test_client.argtypes = [c.c_void_p] * 3
dll.fd_pose_test_learn.argtypes = [c.c_void_p, c.c_int32, c.c_int32]
dll.fd_pose_test_read.argtypes = [c.c_void_p, c.c_int32]
dll.fd_pose_test_read.restype = c.c_int32
proxy = c.create_string_buffer(0x300)
c.memmove(c.addressof(proxy) + 0x1a8, struct.pack('<i', 55), 4)
info, client = OwnedInfo(), Array()

# Missing and stale payloads cannot enable a static fallback directory.
dll.fd_pose_test_owned(proxy, c.byref(info))
assert values(info.all) == [1, 2, 99999] and values(info.owned) == [1]
for array in (info.all, info.owned, info.unread):
    clear(array)
nonce = b'offline-runtime-catalogue-20261112'
(folder / 'pose-request.txt').write_bytes(nonce)


def publish(ids, token=nonce):
    payload = b'FDPCAT01' + struct.pack('<I', len(token)) + token
    payload += struct.pack('<I', len(ids)) + struct.pack('<' + 'i' * len(ids), *ids)
    (folder / 'pose-catalogue.bin').write_bytes(payload)
    return dll.fd_pose_test_catalogue_folder(str(folder))


assert publish([1, 2, 9001], b'older-offline-catalogue') == 0
assert publish([1, 2, 9001]) == 1
dll.fd_pose_test_owned(proxy, c.byref(info))
assert values(info.all) == [1, 2, 99999, 9001] and values(info.owned) == [1, 2, 9001]
assert bytes(info.learn) == bytes((i * 3 + 7) % 256 for i in range(80))
assert values(info.unread) == [2] and real_keys == [1, 2]
dll.fd_pose_test_client(proxy, None, c.byref(client))
assert values(client) == [1, 2, 9001]
dll.fd_pose_test_learn(proxy, 424242, 9001)
assert dll.fd_pose_test_read(proxy, 9001) == 55 and not calls

# A genuine empty account is valid once the live directory is verified. Only
# returned copies receive the catalogue; its empty authoritative keys stay so.
empty_original_owned = True
real_keys[:] = []
dll.fd_pose_test_owned(proxy, c.byref(info))
assert values(info.all) == values(info.owned) == [1, 2, 9001]
assert real_keys == [] and values(info.unread) == [2]
assert bytes(info.learn) == bytes((i * 3 + 7) % 256 for i in range(80))
dll.fd_pose_test_learn(proxy, 424242, 9001)
assert dll.fd_pose_test_read(proxy, 9001) == 55 and not calls
empty_original_owned = False
real_keys[:] = [1, 2]

# Genuine cards retain both research arguments. Empty or malformed source
# ownership does not let a previously displayed virtual card reach a request.
dll.fd_pose_test_learn(proxy, 9001, 1)
assert calls == [('learn', 9001, 1)]
for empty, invalid in ((True, False), (False, True)):
    real_keys[:] = [] if empty else [1, 2]
    invalid_keys = invalid
    dll.fd_pose_test_learn(proxy, 424242, 9001)
    assert dll.fd_pose_test_read(proxy, 9001) == 55
    assert calls == [('learn', 9001, 1)]
invalid_keys = False
real_keys[:] = [1, 2, 9001]
dll.fd_pose_test_learn(proxy, 424242, 9001)
assert dll.fd_pose_test_read(proxy, 9001) == 17
assert calls[-2:] == [('learn', 424242, 9001), ('read', 9001)]

# A later directory cannot remove the old UI's outstanding isolation IDs.
real_keys[:] = []
assert publish([1, 2, 9002]) == 0
before = list(calls)
dll.fd_pose_test_learn(proxy, 424242, 9001)
assert dll.fd_pose_test_read(proxy, 9001) == 55 and calls == before
assert publish([1, 2, 9001]) == 1
for array in (info.all, info.owned, info.unread, client):
    clear(array)
assert not errors and not allocations, (errors, allocations)
report = {'passed': True, 'new_runtime_id_outside_legacy_catalogue': 9001,
          'new_id_covers_owned_client_research_and_read': True,
          'verified_directory_fills_empty_account_result_copies': True,
          'genuine_requests_preserve_arguments': True,
          'empty_invalid_ownership_and_changed_catalogue_keep_isolation': True,
          'game_accessed': False, 'network_accessed': False}
(ROOT / '_build/pose-runtime-catalogue-verification.json').write_text(
    json.dumps(report, indent=2) + '\n', encoding='utf-8')
print('PASS: runtime card 9001 is covered; genuine ownership and cloud request isolation are preserved')
