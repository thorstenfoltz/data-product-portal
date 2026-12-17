import { HttpResponse, http } from 'msw';
import { describe, expect, it, vi } from 'vitest';
import { AssistantDrawer } from '@/components/wizard/assistant-drawer.tsx';
import { server } from '@/tests/mocks/server.ts';
import { renderWithProviders, screen, userEvent, waitFor } from '@/tests/test-utils.tsx';

const ENDPOINT = '*/api/v2/assistant';

function mockStatus(status: { configured: boolean; recipient: string | null; consent_given: boolean }) {
    server.use(http.get(ENDPOINT, () => HttpResponse.json(status)));
}

const ready = { configured: true, recipient: 'some-model (model.example)', consent_given: true };

async function askQuestion(question: string) {
    await waitFor(() => expect(screen.getByLabelText('Your question')).toBeEnabled());
    await userEvent.type(screen.getByLabelText('Your question'), `${question}{Enter}`);
}

function renderDrawer() {
    renderWithProviders(<AssistantDrawer title="Ask the witch" open onClose={vi.fn()} />, {
        routerProps: { initialEntries: ['/studio?tab=explorations'] },
    });
}

describe('AssistantDrawer', () => {
    it('sends the conversation and current page, and links to Portal and docs pages', async () => {
        const requests: unknown[] = [];
        mockStatus(ready);
        server.use(
            http.post(ENDPOINT, async ({ request }) => {
                requests.push(await request.json());
                return HttpResponse.json({
                    id: 'question-1',
                    answer: 'You have one Exploration.',
                    links: [
                        { title: 'My Explorations', url: '/studio?tab=explorations' },
                        { title: 'Explorations docs', url: 'https://docs.example/explorations' },
                    ],
                });
            }),
        );
        renderDrawer();

        await askQuestion('What do I have?');

        expect(await screen.findByText('You have one Exploration.')).toBeInTheDocument();
        expect(screen.getByText('My Explorations')).toHaveAttribute('href', '/studio?tab=explorations');
        expect(screen.getByText('Explorations docs')).toHaveAttribute('target', '_blank');

        await askQuestion('And?');

        await waitFor(() => expect(requests).toHaveLength(2));
        expect(requests[1]).toEqual({
            messages: [
                { role: 'user', content: 'What do I have?' },
                { role: 'assistant', content: 'You have one Exploration.' },
                { role: 'user', content: 'And?' },
            ],
            page: '/studio?tab=explorations',
        });
    });

    it('gives the question back when the assistant fails', async () => {
        mockStatus(ready);
        server.use(http.post(ENDPOINT, () => HttpResponse.json({ detail: 'Too slow' }, { status: 504 })));
        renderDrawer();

        await askQuestion('What do I have?');

        await waitFor(() => expect(screen.getByLabelText('Your question')).toHaveValue('What do I have?'));
        expect(screen.getByText('Which integrations are enabled here?')).toBeInTheDocument();
    });

    it('prints an error when the portal has no AI model set up', async () => {
        mockStatus({ configured: false, recipient: null, consent_given: false });
        renderDrawer();

        expect(await screen.findByText('The assistant is not set up on this portal')).toBeInTheDocument();
        expect(screen.getByLabelText('Your question')).toBeDisabled();
        expect(screen.queryByText('I agree')).not.toBeInTheDocument();
    });

    it('prints an error when its status cannot be loaded', async () => {
        server.use(http.get(ENDPOINT, () => HttpResponse.json({ detail: 'Down' }, { status: 500 })));
        renderDrawer();

        expect(await screen.findByText('The assistant is not available, try again later')).toBeInTheDocument();
        expect(screen.getByLabelText('Your question')).toBeDisabled();
    });

    it('takes no questions until the user agrees to the privacy notice', async () => {
        let consent: unknown;
        mockStatus({ ...ready, consent_given: false });
        server.use(
            http.post(`${ENDPOINT}/consent`, async ({ request }) => {
                consent = await request.json();
                mockStatus(ready);
                return HttpResponse.json(null);
            }),
        );
        renderDrawer();

        expect(await screen.findByText(/some-model \(model\.example\)/)).toBeInTheDocument();
        expect(screen.getByLabelText('Your question')).toBeDisabled();
        expect(screen.queryByText('What do I have access to?')).not.toBeInTheDocument();

        await userEvent.click(screen.getByText('I agree'));

        expect(await screen.findByText('What do I have access to?')).toBeInTheDocument();
        expect(screen.getByLabelText('Your question')).toBeEnabled();
        expect(consent).toEqual({ recipient: 'some-model (model.example)' });
    });

    it('rates an answer', async () => {
        let rating: unknown;
        mockStatus(ready);
        server.use(
            http.post(ENDPOINT, () => HttpResponse.json({ id: 'question-1', answer: 'Two.', links: [] })),
            http.put(`${ENDPOINT}/questions/question-1/rating`, async ({ request }) => {
                rating = await request.json();
                return HttpResponse.json(null);
            }),
        );
        renderDrawer();

        await askQuestion('How many?');
        await userEvent.click(await screen.findByText('No'));

        expect(await screen.findByText('Thanks for your feedback')).toBeInTheDocument();
        expect(rating).toEqual({ helpful: false });
    });
});
