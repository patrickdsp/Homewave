"""What voice control needs, fetched when someone asks for it: Settings > Voice control > Install, or homewave-setup voice.

Three things, all free: whisper.cpp to understand speech (MIT) with its model, Piper to speak (GPL, a program of its own), and a
voice. They go into ~/Homewave/voice, for this user, without administrator rights. Each file is one fixed version and is checked
before it is used. The parts are ready-made Python packages, unpacked into a folder that only hear.py and speak.py look into;
nothing is installed into the system."""
import hashlib, json, os, platform, shutil, sys, threading, time, urllib.request, zipfile
import radiocfg

VOICE = radiocfg.CFG + '/voice'
PARTS = VOICE + '/parts'
MODEL = VOICE + '/ggml-base-q5_1.bin'
MODEL_FROM = ('https://huggingface.co/ggerganov/whisper.cpp/resolve/5359861c739e955e79d9a303bcbc70fb988958b1/ggml-base-q5_1.bin',
              59707625, '422f1ae452ade6f30a004d7e5c6a43195e4433bc370bf23fac9cc591f01a8898')
FROM = 'https://files.pythonhosted.org/packages/'
# Python version ('' any), processor ('' any), bytes, sha256, place
PACKAGES = [
    ('312', 'aarch64', 4179842, '2f28d7543173082c9d953314ce752588d87a1a2f59a7da440422530480cb4b6a',
     'de/90/c3d8f6f76c9ce6b71aa4aca6d6baf063c1f75189b5788546707fa4e5dee5/pywhispercpp-1.5.1-cp312-cp312-manylinux_2_27_aarch64.manylinux_2_28_aarch64.whl'),
    ('312', 'x86_64', 4675850, '973eafb3c27f4bc67f5e13f92491f91cee4ae0dd2d50c1b19c610f34c9ded9d8',
     'fe/e2/0509ccac8e2c89489a1b800aa0e45a79ff3a3c86cb7c0a335c81bbebc89b/pywhispercpp-1.5.1-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl'),
    ('313', 'aarch64', 4179826, '28e0499f88354abbc2c5e60e4e645fe417c43349435f23166b4c115f6f295de1',
     '24/27/a3aa9b10e920f136e34ba554e5acbde9883631998286f84b8e347f79a7ad/pywhispercpp-1.5.1-cp313-cp313-manylinux_2_27_aarch64.manylinux_2_28_aarch64.whl'),
    ('313', 'x86_64', 4675987, '3078c551ae2ee638292333eaa982481c1118306971e4bbe376a24fedf759acf1',
     '39/d6/157f5c0b4b35a8671570a93228bb63eb9cc3fa3bd1c35f2e66375f35889c/pywhispercpp-1.5.1-cp313-cp313-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl'),
    ('314', 'aarch64', 4180770, '39813f1cd3b310c32bc98930f0547c8b2d63d17c8dabd21ec19c4ab23d2c7059',
     '79/1c/a4a3b2a19610c0b66d495b786105e1876968f3e6b7183375b7f910aee353/pywhispercpp-1.5.1-cp314-cp314-manylinux_2_27_aarch64.manylinux_2_28_aarch64.whl'),
    ('314', 'x86_64', 4676340, 'fb9d0ba10ddb7414ec0ce6f8c56d8cb3c0b156e6e68e771418a363af6891b321',
     'c8/7f/bee4244647d2cb4ac9cd5a0ff678e5f835b46e3282602421043a869ee828/pywhispercpp-1.5.1-cp314-cp314-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl'),
    ('', 'aarch64', 34810297, '1105913940446b371c4561a2ddbb06b13aacacaa60cffb1301a2ac982780545e',
     '27/b7/0a071d42471e7bcda79338d5277fe7a7bbb1bd3d47f5df5e4b2a471274e3/piper_tts-1.9.2-cp39-abi3-manylinux_2_17_aarch64.manylinux2014_aarch64.manylinux_2_28_aarch64.whl'),
    ('', 'x86_64', 34809967, 'd6a62533362dc536efba5a71723a53c12676466904bea0ffe0d9e731b2e212a5',
     '3d/45/fc821cfc3d380a754f7056aebbaf89d3b836130466842d29870e347c8dd3/piper_tts-1.9.2-cp39-abi3-manylinux_2_17_x86_64.manylinux2014_x86_64.manylinux_2_28_x86_64.whl'),
    ('312', 'aarch64', 23196724, 'e36c187006e7a7c8b8d6d57f1a209dd63f52430dca6c282b177718ad6b841054',
     '4a/8f/1e43fb994513c7c7a9c6965272ef89d963c1bd4080993a6267bf913701d1/onnxruntime-1.32.0-cp312-cp312-manylinux_2_28_aarch64.whl'),
    ('312', 'x86_64', 27780211, '99e1074c4b2197accd5073052a465361be17b89c093b8ffb6e6bd8f986c52df8',
     'a3/81/55845186c20cba59f614991f4065dea148e48eeb9749893768c85ce64327/onnxruntime-1.32.0-cp312-cp312-manylinux_2_28_x86_64.whl'),
    ('313', 'aarch64', 23195811, '54d02baff2df38777b4c3cc7af326406fe8b8a48f54720f4c446d2d327920a79',
     '96/c7/26be6be3ebe42597a521645a7bb18701ce0716af87af0cd2c9281d2e84a5/onnxruntime-1.32.0-cp313-cp313-manylinux_2_28_aarch64.whl'),
    ('313', 'x86_64', 27780404, '02ea12a28c069ea8510093d95a7f6ff8126bfd9fc5c0d3381c03b80fb2b424ba',
     '92/74/1f7c51522822e93aa91f633ebcd75688e2deebeca5901b2e6da8a8c5ad7c/onnxruntime-1.32.0-cp313-cp313-manylinux_2_28_x86_64.whl'),
    ('314', 'aarch64', 23197888, '4135431395c1f37de0811f452c20a8b774f51812fda6c49611ed9899bbdbeeb4',
     '04/69/325c7e39e7000eadbbbfe39c07b42a3d2958a095cd46eeeb44cc235b2ed9/onnxruntime-1.32.0-cp314-cp314-manylinux_2_28_aarch64.whl'),
    ('314', 'x86_64', 27780528, '48b878f9551d465aa79ee94ecaf49a1f6b5d27f2975efa775ded374db14d0af1',
     '94/b5/cd55e7f1dfcf2e5fbf3a6915a8c6b4cf81df091e81de2db40e58357ffba4/onnxruntime-1.32.0-cp314-cp314-manylinux_2_28_x86_64.whl'),
    ('312', 'aarch64', 15284117, 'a0750f2156d53446caca85663d0b65d67214e1664b9050454a731ea1418d176a',
     'c2/22/82184e9a5b50a4a298e9f8fe0bd8cfc483672dbfea8a3b57c78e2376b139/numpy-2.5.5-cp312-cp312-manylinux_2_27_aarch64.manylinux_2_28_aarch64.whl'),
    ('312', 'x86_64', 15720599, '704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507',
     '99/61/522b973ba38987b22a4a71beaed2ea6ac9fd4f687baaa2bc9a45100625e0/numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl'),
    ('313', 'aarch64', 15278148, 'ae2b8285d0b4eed24739c3ca9ec0fa424a0247489c01e1d5fe2815a599e11d33',
     '57/06/de83b859944409bb9058bc6110581a3d7fc1f54d6df1222744911d7f6b19/numpy-2.5.5-cp313-cp313-manylinux_2_27_aarch64.manylinux_2_28_aarch64.whl'),
    ('313', 'x86_64', 15713899, '824025655df929268bfe6b47ed91a00d14209a6f760847cf150be446829e1ce4',
     '40/d6/68dd5a83914bbcaf32b3165993f7955979916708cb0156d1e28231e18803/numpy-2.5.5-cp313-cp313-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl'),
    ('314', 'aarch64', 15300777, 'cc6eb7502facce90349b4097a26821af224aaa0ab36e78304711cdb544352882',
     '26/5b/5cd4b88a64bb57ca6d3bd6a9e057db445544a2179a2ebf985660e0454648/numpy-2.5.5-cp314-cp314-manylinux_2_27_aarch64.manylinux_2_28_aarch64.whl'),
    ('314', 'x86_64', 15718051, 'c48960d420e90cf305cb1fde0d4e6082cc90512cda87a9acf0b6e04e91cf4abe',
     'a4/1f/fcdce1061fba2bfb2e9bfda01fbd8132d5f7522a4f7c8e2b2f629d54ee38/numpy-2.5.5-cp314-cp314-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl'),
    ('', 'aarch64', 359446, 'c494ba8431716cae99d878cf5c7bacb778e4037b0da3c9b060e93e799705801b',
     '0b/b6/abbc80fa6221c7fd927a65eb7b2e1b2796532f0f275f9af2a43f9dcef36c/protobuf-7.37.1-cp310-abi3-manylinux2014_aarch64.whl'),
    ('', 'x86_64', 360691, 'bd78ca54d30a0569dafd4230d20891906145c06a98343e83bf71b186fca81417',
     '75/4d/b7a3fe939b2401acba4492e7b19881c001cc3de7a2e500147cb7832b880c/protobuf-7.37.1-cp310-abi3-manylinux2014_x86_64.whl'),
    ('', '', 30962, 'd66fbef33012bcb895eed8254f91ced8c3d5ef4ed6019ae3fe96195edd53e6b3',
     'e6/7f/bcc7654037a71c703a330be75a85a76b0b548c8d0edbfe092a662d268724/flatbuffers-26.12.11-py3-none-any.whl'),
    ('', '', 140049, '81383611a09c1bc0b08b76e0fd5829d7c6824c65b27a6aee339da133f4233ea2',
     'ba/7b/5504f91c9c2733f693d7759e50ede5d27119d4da7e5836c46d3b5ff81d56/packaging-26.4-py3-none-any.whl'),
    ('', '', 24305, '5263baab691f8e1af96092fa5137ee17df5bdfbd6cff1fcac4d6ef4bc2e1735f',
     '9a/70/875f4a23bfc4731703a5835487d0d2fb999031bd415e7d17c0ae615c18b7/pathvalidate-3.3.1-py3-none-any.whl'),
]
NOW = {'on': False, 'done': 0, 'all': 1, 'error': ''}
_one = threading.Lock()


def here():
    """This system, as the packages are named: ('314', 'x86_64')."""
    return '%d%d' % sys.version_info[:2], {'amd64': 'x86_64', 'arm64': 'aarch64'}.get(platform.machine().lower(), platform.machine().lower())


def wanted():
    py, cpu = here()
    return [p for p in PACKAGES if p[0] in ('', py) and p[1] in ('', cpu)]


def possible():
    """Whether there are parts for this system."""
    return len(wanted()) == len({p[4].rsplit('/', 1)[1].split('-')[0] for p in PACKAGES}) and platform.libc_ver()[0] == 'glibc'


def _mark():
    return hashlib.sha256(json.dumps([here(), [p[3] for p in wanted()]]).encode()).hexdigest()[:16]


def installed():
    """The parts are here, and fit: after an upgrade of the system to a newer Python they have to be fetched again."""
    try:
        return open(PARTS + '/.fits').read() == _mark() and os.path.getsize(MODEL) == MODEL_FROM[1]
    except OSError:
        return False


def missing():
    """Bytes still to fetch, without a voice."""
    try:
        parts = open(PARTS + '/.fits').read() == _mark()
    except OSError:
        parts = False
    return (0 if parts else sum(p[2] for p in wanted())) + (0 if os.path.exists(MODEL) else MODEL_FROM[1])


def fetch(url, size, sha, to, tell):
    """Download one file and check it; tell(bytes) as they come."""
    h, n = hashlib.sha256(), 0
    with urllib.request.urlopen(url, timeout=30) as r, open(to, 'wb') as f:
        while n <= size and (b := r.read(1 << 18)):
            f.write(b)
            h.update(b)
            n += len(b)
            tell(len(b))
    if h.hexdigest() != sha:
        os.remove(to)
        raise ValueError('not what was expected')


def install(tell=lambda n: None):
    """Fetch and unpack what is missing. What is there already stays until the new parts are complete."""
    os.makedirs(VOICE, exist_ok=True)
    if not possible():
        raise LookupError('Voice control is not available for this system')
    if shutil.disk_usage(VOICE).free < 4 * missing() + 300e6:
        raise LookupError('Not enough space on the server for voice control')
    if not os.path.exists(MODEL):
        fetch(*MODEL_FROM, MODEL + '.part', tell)
        os.replace(MODEL + '.part', MODEL)
    if installed():
        return
    new = PARTS + '.new'
    shutil.rmtree(new, ignore_errors=True)
    os.makedirs(new)
    try:
        for _, _, size, sha, at in wanted():
            w = new + '/one.whl'
            fetch(FROM + at, size, sha, w, tell)
            with zipfile.ZipFile(w) as z:  # extractall keeps every file inside the folder
                z.extractall(new)
            os.remove(w)
        with open(new + '/.fits', 'w') as f:
            f.write(_mark())
        shutil.rmtree(PARTS, ignore_errors=True)
        os.replace(new, PARTS)
    finally:
        shutil.rmtree(new, ignore_errors=True)


def start(after):
    """The same, in the background, for the web page. after(): what comes next, such as a first voice."""
    with _one:
        if NOW['on']:
            return 'Voice control is being installed already'
        NOW.update(on=True, done=0, all=missing() or 1, error='')

    def tell(n):
        NOW['done'] += n

    def work():
        try:
            install(tell)
            after()
        except LookupError as e:
            NOW['error'] = str(e)
        except Exception as e:
            print('voice parts:', type(e).__name__, flush=True)
            NOW['error'] = 'Voice control could not be downloaded. Is the server on the internet?' if isinstance(e, OSError) else 'Voice control could not be installed'
        finally:
            NOW['on'] = False
    threading.Thread(target=work, daemon=True).start()
    return 'Installing voice control'


def remove():
    """Take everything away again: the parts, the model, the voices."""
    shutil.rmtree(VOICE, ignore_errors=True)


def program(script, *args, nice=0):
    """The command and the environment for hear.py or speak.py."""
    here_ = os.path.dirname(os.path.realpath(__file__))
    return (['nice', '-n', str(nice), sys.executable, '-B', f'{here_}/{script}', *map(str, args)], dict(os.environ, PYTHONPATH=PARTS))
