# -*- coding: utf-8 -*-
from flask import Flask, request, jsonify
from flask_cors import CORS
import requests
from bs4 import BeautifulSoup
import time
import random

app = Flask(__name__)
CORS(app)

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
}

def get_replacement_info(detail_link):
    """
    【子功能】进入详情页，查找被什么标准替代了
    """
    try:
        full_url = f"http://www.csres.com/{detail_link}"
        time.sleep(random.uniform(0.3, 0.6)) # 稍微降低延迟
        
        resp = requests.get(full_url, headers=HEADERS, timeout=10)
        resp.encoding = 'gbk'
        soup = BeautifulSoup(resp.text, 'html.parser')
        
        all_tds = soup.find_all('td')
        for i, td in enumerate(all_tds):
            text = td.get_text(strip=True)
            if "被下列标准代替" in text or "被如下标准代替" in text:
                if i + 1 < len(all_tds):
                    new_std = all_tds[i+1].get_text(strip=True)
                    if new_std and len(new_std) > 2:
                        return new_std
        return "未找到明确替代号"
    except Exception as e:
        return "查询替代超时"

def crawl_status(std_code):
    """
    【主功能】搜索标准状态、名称及替代信息
    """
    # 去除空格用于搜索 (例如 GB 50016-2014 -> GB50016-2014)
    search_kw = std_code.replace(" ", "")
    url = f"http://www.csres.com/s.jsp?keyword={search_kw}"
    
    print(f"🔍 正在查询: {std_code} ...")
    
    result = {
        "status": "unknown", 
        "title": "未在工标网检索到名称", # 默认值改一下，区分是否抓取到
        "msg": "未检索到",
        "replacement": ""
    }

    try:
        response = requests.get(url, headers=HEADERS, timeout=15)
        response.encoding = 'gbk'
        soup = BeautifulSoup(response.text, 'html.parser')
        
        # 如果页面包含“抱歉，没有找到”，直接返回
        if "抱歉，没有找到" in soup.get_text():
            result['title'] = "❌ 未收录/格式不符"
            result['msg'] = "数据库无此记录"
            return result

        rows = soup.find_all('tr')
        found = False
        
        # 提取标准里的数字部分（防止 GB/T 匹配到 GB）
        number_part = std_code.split(' ')[-1] if ' ' in std_code else std_code

        for row in rows:
            cols = row.find_all('td')
            # 有效的数据行通常有3列以上
            if len(cols) >= 3:
                row_text = row.get_text()
                
                # 核心匹配：只有行内包含该数字
                if number_part in row_text:
                    found = True
                    
                    # === 🔴 核心修正点在这里 ===
                    # csres 表格结构：
                    # cols[1] 是标准编号 (例如 GB 50016-2014)
                    # cols[2] 是中文标题 (例如 建筑设计防火规范)
                    
                    # 先尝试获取第3列(索引2)作为标题
                    if len(cols) > 2:
                        raw_title = cols[2].get_text(strip=True)
                        # 如果第3列取出来是空的，或者很短，有可能是表格错位，保底用第2列
                        if len(raw_title) > 1:
                            result['title'] = raw_title
                        else:
                            result['title'] = cols[1].get_text(strip=True)
                    else:
                        # 如果没有第3列，才用第2列
                        result['title'] = cols[1].get_text(strip=True)
                    
                    # 获取详情页链接 (通常在第2列或第3列的 <a> 标签里)
                    detail_link = None
                    # 优先在标题列找链接，如果没有，在编号列找
                    link_tag = cols[2].find('a') if len(cols) > 2 else None
                    if not link_tag:
                         link_tag = cols[1].find('a')
                    
                    if link_tag and 'href' in link_tag.attrs:
                        detail_link = link_tag['href']

                    # 判断状态
                    if "废止" in row_text:
                        result['status'] = "expired"
                        result['msg'] = "已废止"
                        if detail_link:
                            result['replacement'] = get_replacement_info(detail_link)
                        break
                    
                    elif "现行" in row_text:
                        result['status'] = "valid"
                        result['msg'] = "现行有效"
                        break
                    
                    elif "即将实施" in row_text:
                        result['status'] = "valid"
                        result['msg'] = "即将实施"
                        break

        if not found:
            result['msg'] = "未匹配到精确结果"
            result['title'] = "⚠️ 疑似编号书写错误"
            
    except Exception as e:
        print(f"Error: {e}")
        result['msg'] = "网络错误"

    return result

@app.route('/check_standards', methods=['POST'])
def check_standards():
    data = request.json
    codes = data.get('codes', [])
    final_results = {}
    
    for code in codes:
        info = crawl_status(code)
        final_results[code] = info
        time.sleep(0.5) # 间隔
        
    return jsonify(final_results)

# ... 前面的代码不变 ...

if __name__ == '__main__':
    # 修改为生产环境模式
    import os
    port = int(os.environ.get("PORT", 5000))
    app.run(host='0.0.0.0', port=port)