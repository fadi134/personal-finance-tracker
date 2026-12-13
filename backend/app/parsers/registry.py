from app.parsers.canara_parser import parse_canara_statement
from app.parsers.sbi_parser import parse_sbi_statement
from app.parsers.federal_parser import parse_federal_statement
PARSERS = {
    "sbi": parse_sbi_statement,
    "canara": parse_canara_statement,
    "federal":parse_federal_statement,
}
