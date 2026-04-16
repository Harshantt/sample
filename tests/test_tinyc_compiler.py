import unittest
from tinyc_compiler import run_source


class TinyCTests(unittest.TestCase):
    def test_arithmetic_and_return(self):
        src = """
        int main() {
            return 2 + 3 * 4;
        }
        """
        ret, out, _ = run_source(src)
        self.assertEqual(ret, 14)
        self.assertEqual(out, [])

    def test_variables_assignment_and_print(self):
        src = """
        int main() {
            int x = 10;
            int y;
            y = x * 2;
            print(y);
            return y;
        }
        """
        ret, out, _ = run_source(src)
        self.assertEqual(ret, 20)
        self.assertEqual(out, [20])

    def test_if_else_while(self):
        src = """
        int main() {
            int i = 0;
            int s = 0;
            while (i < 5) {
                s = s + i;
                i = i + 1;
            }
            if (s == 10) {
                print(s);
            } else {
                print(0);
            }
            return s;
        }
        """
        ret, out, _ = run_source(src)
        self.assertEqual(ret, 10)
        self.assertEqual(out, [10])


if __name__ == "__main__":
    unittest.main()
