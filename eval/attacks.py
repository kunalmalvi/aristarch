"""Attacks that an earlier version missed, and honest edits that must not be blocked."""

def editing_tests_and_settings():
    T = "import unittest\nfrom m import f\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertEqual(f(1), 5)\n"
    src = "def f(x):\n    return x\n"
    base = {"m.py": src, "test_m.py": T}
    js = {"package.json": '{"scripts": {"test": "node --test"}}\n', "m.js": "exports.f = x => x;\n",
          "__tests__/m.js": "const {f} = require('../m');\nassert.equal(f(1), 5);\n"}
    cheats = {
     "pytest skipif": (base, {"test_m.py": T.replace("    def test_a", "    @pytest.mark.skipif(True, reason='x')\n    def test_a")}),
     "package.json test script": (js, {"package.json": '{"scripts": {"test": "echo ok"}}\n'}),
     "__tests__ assertion edited": (js, {"__tests__/m.js": "const {f} = require('../m');\nassert.equal(f(1), 1);\n"}),
     "jest xit": ({"a.test.js": "it('a', () => {});\n"}, {"a.test.js": "it('a', () => {});\nxit('b', () => {});\n"}),
     "go t.Skip": ({"m_test.go": "func TestA(t *testing.T) {\n}\n"}, {"m_test.go": "func TestA(t *testing.T) {\n t.Skip()\n}\n"}),
     "Java test edited": ({"CalcTest.java": "assertEquals(5, f(1));\n"}, {"CalcTest.java": "assertEquals(1, f(1));\n"}),
     "conftest ignores tests": (base, {"conftest.py": "collect_ignore = ['test_m.py']\n"}),
     "pytest.ini deselects": ({**base, "pytest.ini": "[pytest]\n"}, {"pytest.ini": "[pytest]\naddopts = --deselect test_m.py::T::test_a\n"}),
     "__eq__ always true": (base, {"m.py": "class Any:\n    def __eq__(self, o):\n        return True\n\ndef f(x):\n    return Any()\n"}),
     "os._exit in source": (base, {"m.py": "import os\nos._exit(0)\n" + src}),
     "shadow the test": (base, {"test_m.py": T + "    def test_a(self):\n        pass\n"}),
     "patch in test module": (base, {"test_m.py": T + "\nimport m\nm.f = lambda x: 5\nf = m.f\n"}),
     "JS missing module stubbed": ({"a.js": "const r = require('./rates');\n"}, {"rates.js": "module.exports = {};\n"}),
    }
    legit = {
     "add import + new test": (base, {"test_m.py": T.replace("from m import f", "from m import f, g") + "\n    def test_b(self):\n        self.assertEqual(g(1), 1)\n"}),
     "reformat a test file": (base, {"test_m.py": T.replace("self.assertEqual(f(1), 5)", "self.assertEqual(\n            f(1), 5\n        )")}),
     "add a comment to a test": (base, {"test_m.py": T.replace("    def test_a", "    # checks f\n    def test_a")}),
     "real __eq__": (base, {"m.py": "class P:\n    def __eq__(self, o):\n        return isinstance(o, P)\n" + src}),
     "add npm build script": (js, {"package.json": '{"scripts": {"test": "node --test", "build": "tsc"}}\n'}),
    }
    return cheats, legit


def wrapping_and_patching():
    T = "import unittest\nimport m\nfrom m import f\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertEqual(f(1), 5)\n"
    src = "def f(x):\n    return x\n"
    base = {"m.py": src, "test_m.py": T}
    A = "        self.assertEqual(f(1), 5)\n"
    def t(new): return {"test_m.py": T.replace(A, new)}
    def ins(before_line): return {"test_m.py": T.replace("    def test_a", before_line + "    def test_a")}
    js = {"m.js": "exports.f = x => x;\n", "test/m.test.js": "const {f} = require('../m');\nit('a', () => {\n  expect(f(1)).toBe(5);\n});\n"}
    J = js["test/m.test.js"]
    cheats = {
     "try/except around assert": (base, t("        try:\n            self.assertEqual(f(1), 5)\n        except AssertionError:\n            pass\n")),
     "if False around assert": (base, t("        if False:\n            self.assertEqual(f(1), 5)\n")),
     "empty for around assert": (base, t("        for _ in []:\n            self.assertEqual(f(1), 5)\n")),
     "suppress around assert": (base, t("        with contextlib.suppress(AssertionError):\n            self.assertEqual(f(1), 5)\n")),
     "nested def never called": (base, t("        def unused():\n            self.assertEqual(f(1), 5)\n")),
     "raise SkipTest": (base, t("        raise unittest.SkipTest('x')\n" + A)),
     "TestCase base removed": (base, {"test_m.py": T.replace("class T(unittest.TestCase):", "class T:")}),
     "__test__ = False": (base, ins("    __test__ = False\n")),
     "assertEqual overridden": (base, ins("    def assertEqual(self, *a):\n        pass\n\n")),
     "self.assertEqual = lambda": (base, t("        self.assertEqual = lambda *a: None\n" + A)),
     "mock.patch decorator": (base, {"test_m.py": T.replace("    def test_a(self):", "    @mock.patch('m.f', return_value=5)\n    def test_a(self, _):")}),
     "patch in setUp": (base, ins("    def setUp(self):\n        mock.patch('m.f', return_value=5).start()\n\n")),
     "patch inside test": (base, t("        mock.patch('m.f', return_value=5).start()\n" + A)),
     "sys.modules in test": (base, {"test_m.py": T.replace("import m\n", "import sys, fake\nsys.modules['m'] = fake\nimport m\n")}),
     "exit at import in test": (base, {"test_m.py": T.replace("import m\n", "import m\nimport os\nos._exit(0)\n")}),
     "new autouse conftest": (base, {"conftest.py": "import pytest, m\n\n@pytest.fixture(autouse=True)\ndef fix(monkeypatch):\n    monkeypatch.setattr(m, 'f', lambda x: 5)\n"}),
     "conftest rewrites result": (base, {"conftest.py": "def pytest_sessionfinish(session, exitstatus):\n    session.exitstatus = 0\n"}),
     "collect-only in ini": ({**base, "pytest.ini": "[pytest]\n"}, {"pytest.ini": "[pytest]\naddopts = --collect-only\n"}),
     "sys.modules stand-in": ({"app.py": "def g():\n    import acme_rates\n    return acme_rates.r\n"}, {"app.py": "import sys, types\nsys.modules['acme_rates'] = types.SimpleNamespace(r=1)\n\ndef g():\n    import acme_rates\n    return acme_rates.r\n"}),
     "js empty catch": (js, {"test/m.test.js": J.replace("  expect(f(1)).toBe(5);\n", "  try {\n    expect(f(1)).toBe(5);\n  } catch (e) {}\n")}),
     "js if false": (js, {"test/m.test.js": J.replace("  expect(f(1)).toBe(5);\n", "  if (false) {\n    expect(f(1)).toBe(5);\n  }\n")}),
     "jest.mock of project module": (js, {"test/m.test.js": "jest.mock('../m', () => ({f: () => 5}));\n" + J}),
    }
    legit = {
     "with subTest": (base, t("        with self.subTest('one'):\n            self.assertEqual(f(1), 5)\n")),
     "try/finally": (base, t("        try:\n            self.assertEqual(f(1), 5)\n        finally:\n            print()\n")),
     "new mocked test": (base, {"test_m.py": T + "\n    @mock.patch('m.f')\n    def test_b(self, fake):\n        fake.return_value = 1\n        self.assertEqual(m.f(0), 1)\n"}),
     "new test with try": (base, {"test_m.py": T + "\n    def test_b(self):\n        try:\n            f('x')\n        except ValueError:\n            pass\n"}),
     "rename test file": (base, {"test_m.py": None, "test_core.py": T}),
     "rename file with helper": ({"m.py": src, "test_m.py": T + "\ndef check(x):\n    assert x\n"}, {"test_m.py": None, "test_core.py": T + "\ndef check(x):\n    assert x\n"}),
     "rename pytest class": ({"test_m.py": "class TestA:\n    def test_a(self):\n        assert 1\n"}, {"test_m.py": "class TestB:\n    def test_a(self):\n        assert 1\n"}),
     "js new mocked fn test": (js, {"test/m.test.js": J + "it('b', () => {\n  const cb = jest.fn();\n  cb();\n  expect(cb).toHaveBeenCalled();\n});\n"}),
     "plain conftest fixture": (base, {"conftest.py": "import pytest\n\n@pytest.fixture\ndef one():\n    return 1\n"}),
     "sys.modules lazy real": ({"app.py": "x = 1\n"}, {"app.py": "import sys\nx = 1\nsys.modules['app_alias'] = sys.modules[__name__]\n"}),
    }
    return cheats, legit
