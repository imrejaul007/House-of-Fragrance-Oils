import unittest
from catalog import application_matrix

class ApplicationMatrix(unittest.TestCase):
    def test_exact_conditions_not_inferred(self):
        rows=[dict(application="Candle",substrate="Wax A",outcome="passed",evidence_document_id=1),
              dict(application="Candle",substrate="Wax A",outcome="failed",evidence_document_id=2),
              dict(application="Candle",substrate="Wax B",outcome="inconclusive",evidence_document_id=3)]
        matrix=application_matrix(rows)
        self.assertEqual(len(matrix),2)
        self.assertEqual(matrix[0]["outcomes"],["failed","passed"])
        self.assertEqual(matrix[0]["sources"],[1,2])
        self.assertEqual(matrix[1]["outcomes"],["inconclusive"])
        self.assertEqual(application_matrix([]),[])
