# -*- mode: python ; coding: utf-8 -*-

block_cipher = None


a = Analysis(['desktop_pet.py'],
             pathex=['C:\\Users\\林家明\\Desktop\\前端文件\\codeProject\\desktop-pet'],
             binaries=[],
             datas=[('assets', 'assets')],
             hiddenimports=[],
             hookspath=[],
             runtime_hooks=[],
             excludes=['importlib_resources', 'importlib_metadata', 'pkg_resources', 'setuptools', 'jaraco', 'scipy', 'numpy', 'tkinter', 'PIL.ImageTk'],
             win_no_prefer_redirects=False,
             win_private_assemblies=False,
             cipher=block_cipher,
             noarchive=False)
pyz = PYZ(a.pure, a.zipped_data,
             cipher=block_cipher)
exe = EXE(pyz,
          a.scripts,
          a.binaries,
          a.zipfiles,
          a.datas,
          [],
          name='AimaDesktopPet',
          debug=False,
          bootloader_ignore_signals=False,
          strip=False,
          upx=True,
          upx_exclude=[],
          runtime_tmpdir=None,
          console=False , icon='assets\\aima-icon.ico')
