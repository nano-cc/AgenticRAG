import requests

github_token = "eyJ0eXBlIjoiSldUIiwiYWxnIjoiSFM1MTIifQ.eyJqdGkiOiI1NjMwMDMwMSIsInJvbCI6IlJPTEVfUkVHSVNURVIiLCJpc3MiOiJPcGVuWExhYiIsImlhdCI6MTc3NDM2MzU2NywiY2xpZW50SWQiOiJsa3pkeDU3bnZ5MjJqa3BxOXgydyIsInBob25lIjoiIiwib3BlbklkIjpudWxsLCJ1dWlkIjoiZTQyODU1ZTYtZjVhNi00NjBlLTkxODktMWRiMDRiMzZmNTVmIiwiZW1haWwiOiIiLCJleHAiOjE3ODIxMzk1Njd9.dboFHucPr3AIn7RO8LQOkBRPEnzwPexK4seCO9chF9scna15tT7rS6kxVnz7scm8CSJHExmAp8hHjhKk3nyfWg"
token = "eyJ0eXBlIjoiSldUIiwiYWxnIjoiSFM1MTIifQ.eyJqdGkiOiI4NzAwMDk2NyIsInJvbCI6IlJPTEVfUkVHSVNURVIiLCJpc3MiOiJPcGVuWExhYiIsImlhdCI6MTc3NDM1ODQ5MCwiY2xpZW50SWQiOiJsa3pkeDU3bnZ5MjJqa3BxOXgydyIsInBob25lIjoiIiwib3BlbklkIjpudWxsLCJ1dWlkIjoiODJmOWUyMmUtYzFkMS00YjNiLWIxZTItNzlkZGEwMWRlY2MzIiwiZW1haWwiOiIiLCJleHAiOjE3ODIxMzQ0OTB9.PdViO77shQlbwiNTeGpxtxCsvy0nRvhd44loNjr0U0tSXabiznkzqp8Lfh771OUUzdu9WUCLmX0S2nUyyvi6UQ"
url = "https://mineru.net/api/v4/file-urls/batch"
header = {
    "Content-Type": "application/json",
    "Authorization": f"Bearer {github_token}"
}
data = {
    "files": [
        {"name": "农药分析手册_part4_735_to_954.pdf", "data_id": "first"},
        {"name": "农药分析手册_part5_954_to_1109.pdf", "data_id": "first"},
        {"name": "农药分析手册_part6_1109_to_1161.pdf", "data_id": "first"},
    ],
    "model_version": "vlm"
}
file_path = [
    "/mnt/Data/projs/AgentProjs/UltimateRAG/data/pdfs/农药分析手册_part4_735_to_954.pdf",
    "/mnt/Data/projs/AgentProjs/UltimateRAG/data/pdfs/农药分析手册_part5_954_to_1109.pdf",
    "/mnt/Data/projs/AgentProjs/UltimateRAG/data/pdfs/农药分析手册_part6_1109_to_1161.pdf",
]
try:
    response = requests.post(url, headers=header, json=data)
    if response.status_code == 200:
        result = response.json()
        print('response success. result:{}'.format(result))
        if result["code"] == 0:
            batch_id = result["data"]["batch_id"]
            urls = result["data"]["file_urls"]
            print('batch_id:{},urls:{}'.format(batch_id, urls))
            for i in range(0, len(urls)):
                with open(file_path[i], 'rb') as f:
                    res_upload = requests.put(urls[i], data=f)
                    if res_upload.status_code == 200:
                        print(f"{urls[i]} upload success")
                    else:
                        print(f"{urls[i]} upload failed")
        else:
            print('apply upload url failed,reason:{}'.format(result["msg"]))
    else:
        print('response not success. status:{} ,result:{}'.format(
            response.status_code, response))
except Exception as err:
    print(err)
