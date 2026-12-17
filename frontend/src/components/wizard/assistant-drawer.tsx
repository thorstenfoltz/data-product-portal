import { Alert, Button, Card, Drawer, Flex, Input, type InputRef, Skeleton, Space, Typography, theme } from 'antd';
import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useLocation } from 'react-router';
import { AnswerRating } from '@/components/wizard/answer-rating.tsx';
import { PrivacyNotice } from '@/components/wizard/privacy-notice.tsx';
import {
    type AssistantLink,
    type AssistantMessage,
    AssistantRole,
    useAskAssistantMutation,
    useGetAssistantStatusQuery,
} from '@/store/api/services/generated/assistantApi.ts';

const MAX_MESSAGES = 19;
const MAX_QUESTION_LENGTH = 1000;

type ChatMessage = AssistantMessage & { id?: string; links?: AssistantLink[] };

type Props = {
    title: string;
    open: boolean;
    onClose: () => void;
};

export function AssistantDrawer({ title, open, onClose }: Props) {
    const { t } = useTranslation();
    const { token } = theme.useToken();
    const { pathname, search } = useLocation();
    const [messages, setMessages] = useState<ChatMessage[]>([]);
    const [question, setQuestion] = useState('');
    const { data: status, isError } = useGetAssistantStatusQuery(undefined, { skip: !open });
    const [askAssistant, { isLoading }] = useAskAssistantMutation();
    const isReady = status?.consent_given ?? false;
    const endRef = useRef<HTMLDivElement>(null);
    const inputRef = useRef<InputRef>(null);

    useEffect(() => {
        if (messages.length) endRef.current?.scrollIntoView?.({ block: 'end' });
    }, [messages]);

    useEffect(() => {
        if (isReady) inputRef.current?.focus();
    }, [isReady]);

    const ask = async (content: string) => {
        if (!content.trim() || isLoading) return;
        const conversation: ChatMessage[] = [...messages, { role: AssistantRole.User, content: content.trim() }];
        setMessages(conversation);
        setQuestion('');
        try {
            const { id, answer, links } = await askAssistant({
                messages: conversation.slice(-MAX_MESSAGES).map(({ role, content }) => ({ role, content })),
                page: pathname + search,
            }).unwrap();
            setMessages([...conversation, { role: AssistantRole.Assistant, content: answer, id, links }]);
        } catch {
            setMessages(messages);
            setQuestion(content);
        }
    };

    const suggestions = [
        t('What do I have access to?'),
        t('How do I request access to an Output Port?'),
        t('Which integrations are enabled here?'),
    ];

    return (
        <Drawer
            title={title}
            open={open}
            onClose={onClose}
            mask={false}
            afterOpenChange={(isOpen) => isOpen && inputRef.current?.focus()}
            footer={
                <Space.Compact block>
                    <Input
                        ref={inputRef}
                        value={question}
                        onChange={(e) => setQuestion(e.target.value)}
                        onPressEnter={() => ask(question)}
                        maxLength={MAX_QUESTION_LENGTH}
                        disabled={isLoading || !isReady}
                        placeholder={t('Ask about the portal')}
                        aria-label={t('Your question')}
                    />
                    <Button
                        type="primary"
                        onClick={() => ask(question)}
                        loading={isLoading}
                        disabled={!question.trim() || !isReady}
                    >
                        {t('Ask')}
                    </Button>
                </Space.Compact>
            }
        >
            <Flex vertical gap="middle" aria-live="polite">
                {!status && !isError && <Skeleton active />}
                {isError && (
                    <Alert type="error" showIcon title={t('The assistant is not available, try again later')} />
                )}
                {status && !status.configured && (
                    <Alert
                        type="error"
                        showIcon
                        title={t('The assistant is not set up on this portal')}
                        description={t('Ask an administrator of this portal to connect it to an AI model.')}
                    />
                )}
                {status?.recipient && !status.consent_given && <PrivacyNotice recipient={status.recipient} />}
                {isReady && messages.length === 0 && (
                    <>
                        <Typography.Text>
                            {t(
                                'I can explain how the portal works, point you to the right page and look up what you have here. I cannot change anything or read the data itself.',
                            )}
                        </Typography.Text>
                        {suggestions.map((suggestion) => (
                            <Button key={suggestion} onClick={() => ask(suggestion)}>
                                {suggestion}
                            </Button>
                        ))}
                    </>
                )}
                {messages.map(({ role, content, id, links }, index) => (
                    <Card
                        // biome-ignore lint/suspicious/noArrayIndexKey: messages are only ever appended
                        key={index}
                        size="small"
                        style={role === AssistantRole.User ? { background: token.colorPrimaryBg } : undefined}
                    >
                        <Flex vertical gap="small">
                            <Typography.Text style={{ whiteSpace: 'pre-wrap' }}>{content}</Typography.Text>
                            {links?.map(({ title, url }) =>
                                url.startsWith('/') ? (
                                    <Link key={url} to={url}>
                                        {title}
                                    </Link>
                                ) : (
                                    <a key={url} href={url} target="_blank" rel="noopener noreferrer">
                                        {title}
                                    </a>
                                ),
                            )}
                            {id && <AnswerRating id={id} />}
                        </Flex>
                    </Card>
                ))}
                {isLoading && <Typography.Text type="secondary">{t('Looking it up...')}</Typography.Text>}
                <div ref={endRef} />
            </Flex>
        </Drawer>
    );
}
