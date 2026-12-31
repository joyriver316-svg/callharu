"""No live network calls or credentials."""
import json
import os
import unittest
from unittest.mock import patch
from admin.policies import policy_delivery as d

class Transport(unittest.TestCase):
    @patch.dict(os.environ,{"CG_SMTP_HOST":"example.invalid","CG_SMTP_PORT":"587",
        "CG_SMTP_FROM":"from@example.invalid","CG_SMTP_USER":"user","CG_SMTP_PASSWORD":"fake"})
    @patch.object(d.smtplib,"SMTP")
    def test_mail(self,smtp):
        d.mail("to@example.invalid","D-1","반려")
        client=smtp.return_value.__enter__.return_value
        client.starttls.assert_called_once()
        client.login.assert_called_once_with("user","fake")
        msg=client.send_message.call_args.args[0]
        self.assertEqual(str(msg["To"]),"to@example.invalid")
        self.assertIn("반려",msg.get_content())
        d.mail("to@example.invalid","001234","비밀번호 재설정")
        msg=client.send_message.call_args.args[0]
        self.assertNotIn("001234",str(msg["Subject"]))
        self.assertIn("001234",msg.get_content())

    @patch.dict(os.environ,{"CG_SOLAPI_KEY":"key","CG_SOLAPI_SECRET":"secret",
        "CG_SOLAPI_PF_ID":"pf","CG_SOLAPI_TEMPLATE_ID":"tpl"})
    @patch.object(d.http.client,"HTTPSConnection")
    def test_kakao(self,https):
        client=https.return_value
        res=client.getresponse.return_value
        res.status=200
        res.read.return_value=b'{"groupInfo":{"count":{"registeredSuccess":1}}}'
        d.kakao("01000000000","D-1","승인 요청")
        method,path,body,headers=client.request.call_args.args
        self.assertEqual(path,"/messages/v4/send-many/detail")
        self.assertTrue(headers["Authorization"].startswith("HMAC-SHA256 apiKey=key,"))
        opts=json.loads(body)["messages"][0]["kakaoOptions"]
        self.assertTrue(opts["disableSms"])
        self.assertEqual(opts["variables"],{"#{상태}":"승인 요청","#{관리번호}":"D-1"})
        d.kakao("01000000000","001234","비밀번호 재설정")
        self.assertEqual(json.loads(client.request.call_args.args[2])["messages"][0]["kakaoOptions"]["variables"],
                         {"#{인증번호}":"001234"})
        res.read.return_value=b'{"failedMessageList":[{}]}' 
        with self.assertRaises(ValueError):
            d.kakao("01000000000","D-1","반려")
        res.status=429
        with self.assertRaises(d.Temporary):
            d.kakao("01000000000","D-1","반려")
