"""独立核对历史、监督区间、动作标签和成对语料。"""

from forum.terminal.result import Failure, Success
from training.forum_lora.corpus import samples
from training.forum_lora.learning.encoding import encode
from training.forum_lora.learning.schema import Row


class Letters:
    """用单字符词表使边界和移位可以手算。"""

    def apply_chat_template(self, messages: list[Row], *, tools: list[Row], tokenize: bool,
                            add_generation_prompt: bool, enable_thinking: bool) -> str:
        """在历史中保留一次旧工具调用，只有末次动作参与监督。"""
        prior = 'history <tool_call>\n<function=work>\nprevious result\n'
        if add_generation_prompt:
            return prior
        name = 'forum_append' if 'forum_append' in str(messages[-1]) else 'work'
        return prior + f'<tool_call>\n<function={name}>\n</function>\n</tool_call><|im_end|>\n'

    def decode(self, tokens: list[int], *, skip_special_tokens: bool, clean_up_tokenization_spaces: bool) -> str:
        """精确还原字符，保留所有标记。"""
        return ''.join(map(chr, tokens))

    def encode(self, text: str, *, add_special_tokens: bool) -> list[int]:
        """逐字符编码且不自动拼接特殊词元。"""
        return list(map(ord, text))


def test_mask() -> None:
    """无论目标是哪种工具，历史和模板前缀都不作为预测目标。"""
    for sample in samples():
        outcome = encode(Letters(), sample, 1024)
        assert isinstance(outcome, Success)
        record = outcome.value
        text = ''.join(map(chr, record.ids))
        assert text[record.start:].startswith('<tool_call>')
        assert record.start == text.rindex('<tool_call>')
        assert text[record.decision:].startswith(sample.target)
        assert record.post == ord('f') and record.work == ord('w')
        assert text.endswith('<|im_end|>')
        assert isinstance(encode(Letters(), sample, record.start), Failure)
