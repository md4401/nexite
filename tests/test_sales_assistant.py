import unittest

import sales_assistant


class SalesAssistantTests(unittest.TestCase):
    def test_classifies_every_supported_intent_and_normalizes_accents(self):
        cases = {
            "PARAR!": "stop",
            "Quero falar com um atendente": "human",
            "Qual é o preço?": "price",
            "Quem configura o domínio?": "domain",
            "A manutenção é mensal?": "maintenance",
            "Como aprovo a versão?": "approval",
            "Já fiz o pagamento via pix": "payment",
            "Quando será a entrega do site?": "delivery",
            "Está no ar?": "delivery",
            "Quero mudar a cor": "changes",
            "Olá, tudo bem?": "unknown",
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(sales_assistant.classify(text), expected)

    def test_opt_out_requires_an_explicit_short_phrase(self):
        self.assertEqual(sales_assistant.classify("Não quero receber mensagens."), "stop")
        self.assertEqual(sales_assistant.classify("não quero mudar cor"), "changes")
        self.assertEqual(sales_assistant.classify("não quero trocar o texto"), "changes")
        self.assertEqual(sales_assistant.classify("Não quero mudar o preço agora"), "changes")

    def test_answer_quotes_only_context_values_and_identifies_automation(self):
        context = {"name": "Barbearia Horizonte", "price": "497.00", "monthly": "79.00",
                   "preview_url": "https://example.test/preview/abc"}
        result = sales_assistant.answer("Quanto custa?", context)
        self.assertEqual(result["intent"], "price")
        self.assertIn("assistente automático", result["text"])
        self.assertIn("R$ 497.00", result["text"])
        self.assertIn("R$ 79.00", result["text"])
        self.assertIn(context["preview_url"], result["text"])
        self.assertIn("ainda não está ativada", result["text"])
        self.assertFalse(result["handoff"])

    def test_domain_and_change_requests_go_to_human_without_inventing_terms(self):
        for message in ("Como fica o domínio?", "Quero mudar as fotos"):
            result = sales_assistant.answer(message, {"name": "Loja Exemplo"})
            self.assertTrue(result["handoff"])
            self.assertIn("equipe", result["text"])
        domain = sales_assistant.answer("Quem configura o domínio?", {})["text"].casefold()
        self.assertIn("precisam ser confirmados", domain)
        self.assertNotIn("dominio incluso", domain)

    def test_maintenance_is_never_described_as_active_recurring_billing(self):
        result = sales_assistant.answer("Qual a mensalidade?", {"monthly": "79.00"})
        self.assertIn("R$ 79.00 por mês", result["text"])
        self.assertIn("cobrança recorrente ainda não está ativada", result["text"])

    def test_payment_claims_confirmation_only_for_paid_or_published_status(self):
        pending = sales_assistant.answer("Paguei", {"status": "awaiting_payment", "checkout_url": "https://pay.example.test/x"})
        self.assertNotIn("pagamento consta como confirmado", pending["text"])
        self.assertIn("Ainda não consta confirmação", pending["text"])
        paid = sales_assistant.answer("Pagamento", {"status": "paid"})
        self.assertIn("pagamento consta como confirmado", paid["text"])
        unknown = sales_assistant.answer("Pagamento", {})
        self.assertTrue(unknown["handoff"])
        self.assertIn("Não consigo confirmar", unknown["text"])

    def test_delivery_shows_only_a_confirmed_published_site_url(self):
        published = sales_assistant.answer("Quero o link do site", {"status": "published", "site_url": "https://site.example.test"})
        self.assertIn("https://site.example.test", published["text"])
        pending = sales_assistant.answer("Quero receber o site", {"status": "paid", "site_url": "https://site.example.test"})
        self.assertNotIn("https://site.example.test", pending["text"])
        self.assertTrue(pending["handoff"])

    def test_approval_uses_only_private_or_original_link(self):
        result = sales_assistant.answer("Como aprovo?", {"portal_url": "https://example.test/cliente/private"})
        self.assertIn("https://example.test/cliente/private", result["text"])
        without_link = sales_assistant.answer("Aprovar", {})
        self.assertIn("link privado", without_link["text"])
        self.assertTrue(without_link["handoff"])

    def test_unknown_intent_offers_supported_paths(self):
        result = sales_assistant.answer("Olá", {})
        self.assertEqual(result["intent"], "unknown")
        self.assertIn("preço, demonstração ou pagamento", result["text"])
        self.assertIn("pessoa da equipe", result["text"])


if __name__ == "__main__":
    unittest.main()
