"""Bounded, single-code-point predicates used by the Pine pattern automaton."""
import re
from bisect import bisect_right
from unicodedata import category

from .scalar_functions import ScalarError


class PatternError(ScalarError):
    code = 'REGEX_PATTERN'


_GENERAL = """
    Lu Ll Lt Lm Lo Mn Mc Me Nd Nl No Pc Pd Ps Pe Pi Pf Po Sm Sc Sk So Zs Zl Zp Cc Cf Cs Co Cn
""".split()
_HORIZONTAL = '\t \xa0\u1680\u180e\u202f\u205f\u3000'
_VERTICAL = '\n\v\f\r\x85\u2028\u2029'
_CONTROL = {'a':'\a', 'f':'\f', 'n':'\n', 'r':'\r', 't':'\t', 'e':'\x1b', 'b':'\b'}


def alphabetic(char):
    from .regex_unicode_data import ALPHABETIC
    return bisect_right(ALPHABETIC,ord(char)) % 2 == 1


def script_or_block(name):
    from .regex_unicode_data import BLOCKS, BLOCK_ALIASES, SCRIPTS, SCRIPT_ALIASES
    for prefix in ('Is','In','Script=','sc=','Block=','blk='):
        if not name.startswith(prefix):
            continue
        suffix = name[len(prefix):]
        if not suffix.isascii() or not re.fullmatch('[a-zA-Z0-9_-]+',suffix):
            raise PatternError('Invalid Unicode property name.')
        key = suffix.lower().replace('-','').replace('_','')
        if prefix in ('Is','Script=','sc='):
            points = SCRIPTS.get(SCRIPT_ALIASES.get(key,key))
        else:
            points = BLOCKS.get(BLOCK_ALIASES.get(key,key))
        if points:
            return lambda c: bisect_right(points,ord(c)) % 2 == 1
        break
    return None


def word(char, unicode):
    if unicode:
        return (alphabetic(char) or category(char) in ('Mn','Mc','Me','Nd','Nl','Pc')
                or char in '\u200c\u200d')
    return char.isascii() and (char.isalnum() or char == '_')


def inverted(test, negative):
    return (lambda c: not test(c)) if negative else test


def general(name, flags):
    if name.startswith(('gc=', 'general_category=')):
        name = name.split('=',1)[1]
    elif test := script_or_block(name):
        return test
    else:
        name = name.removeprefix('Is')
    if name in _GENERAL:
        if name in ('Lu','Ll','Lt') and 'i' in flags:
            return lambda c: category(c) in ('Lu','Ll','Lt')
        return lambda c: category(c) == name
    if len(name)==1 and name in 'LMNPSZC':
        return lambda c: category(c).startswith(name)
    if name in ('LC','L&'):
        return lambda c: category(c) in ('Lu','Ll','Lt')
    if name == 'ASCII':
        return str.isascii
    if name == 'Assigned':
        return lambda c: category(c) != 'Cn'
    if name == 'Any':
        return lambda c: True
    if name == 'Alphabetic':
        return alphabetic
    if name == 'White_Space':
        return lambda c: c in '\t\n\v\f\r\x85' or category(c).startswith('Z')
    if name in ('Lowercase','Uppercase'):
        return str.islower if name=='Lowercase' else str.isupper
    # POSIX names use ASCII until the Unicode class option is enabled.
    test = {'Lower':str.islower, 'Upper':str.isupper, 'Alpha':alphabetic,
            'Digit':str.isdecimal, 'Alnum':lambda c: alphabetic(c) or c.isdecimal(),
            'Space':general('White_Space',flags),
            'XDigit':lambda c: c.isdecimal() or c in 'ABCDEFabcdefＡＢＣＤＥＦａｂｃｄｅｆ',
            'Blank':lambda c: c=='\t' or category(c)=='Zs',
            'Cntrl':lambda c: category(c)=='Cc',
            'Graph':lambda c: c.isprintable() and not c.isspace(),
            'Print':str.isprintable,
            'Punct':lambda c: category(c).startswith('P') if 'U' in flags
                    else c.isprintable() and not c.isalnum() and c!=' '}.get(name)
    if test is None:
        raise PatternError('Unknown Unicode character property.')
    if name in ('Upper','Lower') and 'i' in flags:
        test = str.isalpha
    return test if 'U' in flags else lambda c: c.isascii() and test(c)


def char_atom(text, index, flags):
    """Return a literal (range endpoint) or a predicate, and the new cursor."""
    if text[index] != '\\':
        return text[index], index+1
    if index+1 >= len(text):
        raise PatternError('Trailing escape in regex.')
    token = text[index+1]
    index += 2
    if token in 'pP':
        if text.startswith('{',index):
            end = text.find('}',index+1)
            if end < 0:
                raise PatternError('Unclosed Unicode property.')
            name = text[index+1:end]
            index = end+1
        else:
            name = text[index:index+1]
            index += 1
        return inverted(general(name,flags),token=='P'),index
    if token in 'xUu':
        if token == 'x' and text.startswith('{',index):
            end = text.find('}',index+1)
            if end<=index+1:
                raise PatternError('Invalid hexadecimal escape.')
            value = text[index+1:end]
            index = end+1
        else:
            width = {'x':2,'u':4,'U':8}[token]
            value = text[index:index+width]
            if len(value)!=width:
                raise PatternError('Incomplete hexadecimal escape.')
            index += width
        if not re.fullmatch('[a-fA-F0-9]+',value) or int(value,16)>0x10ffff:
            raise PatternError('Invalid hexadecimal escape.')
        return chr(int(value,16)), index
    if token in 'dDsSwWhHvV':
        unicode = 'U' in flags
        test = {'w':lambda c: word(c,unicode),
                'd':str.isdecimal if unicode else lambda c: '0'<=c<='9',
                's':general('White_Space', flags) if unicode else lambda c: c in ' \t\n\v\f\r',
                'h':lambda c: c in _HORIZONTAL or '\u2000'<=c<='\u200a',
                'v':lambda c: c in _VERTICAL}[token.lower()]
        return inverted(test,token.isupper()), index
    if token in _CONTROL:
        return _CONTROL[token], index
    if token.isascii() and token.isalnum():
        raise PatternError('Unsupported regex escape.')
    return token,index


def case_mode(flags):
    if 'i' not in flags:
        return 0
    return re.I if 'u' in flags or 'U' in flags else re.I | re.ASCII


def predicate(atom, flags):
    if not isinstance(atom,str):
        return atom
    mode = case_mode(flags)
    return re.compile(re.escape(atom),mode).fullmatch if mode else atom.__eq__


def skip_verbose(text, index, flags):
    if 'x' in flags:
        while index<len(text):
            if text[index].isspace():
                index += 1
            elif text[index]=='#':
                newline = text.find('\n',index)
                index = len(text) if newline<0 else newline+1
            else:
                break
    return index


def character_class(text, start, flags, depth=0):
    if depth >= 64:
        raise ScalarError('Regex exceeds character class nesting budget.')
    index = skip_verbose(text,start+1,flags)
    negate = text.startswith('^',index)
    index += int(negate)
    clauses = []
    tests = []
    while True:
        index = skip_verbose(text,index,flags)
        if index==len(text) or text[index]==']':
            break
        if text.startswith('&&',index):
            if not tests:
                raise PatternError('Missing character class operand.')
            clauses.append(tests)
            tests = []
            index += 2
            continue
        if text[index]=='[':
            nested,index,_ = character_class(text,index,flags,depth+1)
            tests.append(nested)
            continue
        atom,index = char_atom(text,index,flags)
        index = skip_verbose(text,index,flags)
        if (text.startswith('-',index) and (last:=skip_verbose(text,index+1,flags))<len(text)
                and text[last]!=']'):
            end,index = char_atom(text,last,flags)
            if not isinstance(atom,str) or not isinstance(end,str) or atom>end:
                raise PatternError('Invalid regex character range.')
            tests.append(re.compile('[' + re.escape(atom) + '-' + re.escape(end) + ']',case_mode(flags)).fullmatch)
        else:
            tests.append(predicate(atom,flags))
    if not tests or index==len(text):
        raise PatternError('Empty or unclosed regex character class.')
    clauses.append(tests)

    def matches(c):
        return all(any(test(c) for test in clause) for clause in clauses) != negate
    return matches,index+1,index-start
