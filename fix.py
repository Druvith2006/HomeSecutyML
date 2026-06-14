with open('yolov9/models/experimental.py', 'r') as f:
    content = f.read()

content = content.replace(
    "ckpt = torch.load(attempt_download(w), map_location='cpu')",
    "ckpt = torch.load(attempt_download(w), map_location='cpu', weights_only=False)"
)

with open('yolov9/models/experimental.py', 'w') as f:
    f.write(content)

print('Fixed!')