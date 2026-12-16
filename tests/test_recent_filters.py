# 代码目的：验证最近项目的过滤与解析。
# 代码逻辑：1. 构造独立路径。2. 模拟缺失的书签。3. 断言顺序和排除规则。
# 必需输入：仓库 main.py
# 预期输出：unittest 结果
import os
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

import main


class RecentFilters(unittest.TestCase):
    def test_filters(self):
        with tempfile.TemporaryDirectory() as root:
            a, b, c, d = (Path(root) / name for name in ('a', 'b', 'c', 'ca'))
            c.mkdir()
            for path in (a, b, c / 'file', d):
                path.touch()
            os.link(a, Path(root) / 'alias')
            with patch.dict(os.environ, ExcludedFiles=root + '/missing:' + str(a),
                            ExcludedFolders=str(c)):
                paths = [d, a, b, c, d, c / 'file', Path(root) / 'alias', Path(root) / 'gone']
                self.assertEqual([p for p, _ in main.checked_items(map(str, paths))],
                                 [str(d), str(b)])

    def test_missing_bookmark(self):
        records = [{}, {'file-bookmark': b'a'}, {}, {'file-bookmark': b'b'}]
        with patch.object(main.ccl_bplist, 'load', return_value={'FXRecentFolders': records}), \
                patch.object(main, 'BLOBParser_human', side_effect=lambda x: x):
            self.assertEqual(main.ParseFinderPlist(__file__), [b'a', b'b'])

    def test_pinyin(self):
        self.assertEqual(main.convert2Pinyin('中文'), ' zhong wen ')
