import logging
import re


class RedactAccessLinks(logging.Filter):
    pattern = re.compile(r"(/acesso/(?:confirmar|redefinir)/)[A-Za-z0-9_-]+")

    def filter(self, record):
        record.msg = self.pattern.sub(r"\1[link-privado]", record.getMessage())
        record.args = ()
        return True
