package com.rthavti.rambo

import android.Manifest
import android.content.ActivityNotFoundException
import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.speech.RecognizerIntent
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Face
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.List
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Share
import androidx.compose.material3.Icon
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import com.rthavti.rambo.ui.AgentsScreen
import com.rthavti.rambo.ui.AskScreen
import com.rthavti.rambo.ui.Bg
import com.rthavti.rambo.ui.Cyan
import com.rthavti.rambo.ui.Dim
import com.rthavti.rambo.ui.HomeScreen
import com.rthavti.rambo.ui.LedgerScreen
import com.rthavti.rambo.ui.PanelBg
import com.rthavti.rambo.ui.RamboTheme
import com.rthavti.rambo.ui.SettingsScreen

class MainActivity : ComponentActivity() {
    private val vm: MainViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            RamboTheme {
                val notifPerm = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { }
                LaunchedEffect(Unit) {
                    if (Build.VERSION.SDK_INT >= 33) notifPerm.launch(Manifest.permission.POST_NOTIFICATIONS)
                }
                val speech = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) { res ->
                    val heard = res.data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)?.firstOrNull()
                    if (!heard.isNullOrBlank()) vm.ask(heard)
                }
                val onMic = {
                    vm.voice.stop()
                    val i = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
                        .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                        .putExtra(RecognizerIntent.EXTRA_LANGUAGE, "en-IN")
                        .putExtra(RecognizerIntent.EXTRA_PROMPT, "Ask Rambo")
                    try { speech.launch(i) } catch (e: ActivityNotFoundException) {
                        Toast.makeText(this, "No speech recognizer on this phone. Install Google app or type instead.", Toast.LENGTH_LONG).show()
                    }
                }
                var tab by rememberSaveable { mutableIntStateOf(0) }
                val tabs: List<Pair<String, ImageVector>> = listOf(
                    "Home" to Icons.Filled.Home, "Agents" to Icons.Filled.Share, "Ask" to Icons.Filled.Face,
                    "Ledger" to Icons.Filled.List, "Settings" to Icons.Filled.Settings
                )
                Scaffold(
                    containerColor = Bg,
                    bottomBar = {
                        NavigationBar(containerColor = PanelBg) {
                            tabs.forEachIndexed { i, (label, icon) ->
                                NavigationBarItem(
                                    selected = tab == i, onClick = { tab = i },
                                    icon = { Icon(icon, contentDescription = label) }, label = { Text(label) },
                                    colors = NavigationBarItemDefaults.colors(selectedIconColor = Cyan, selectedTextColor = Cyan, unselectedIconColor = Dim, unselectedTextColor = Dim, indicatorColor = Bg)
                                )
                            }
                        }
                    }
                ) { pad ->
                    Box(Modifier.fillMaxSize().padding(pad)) {
                        when (tab) {
                            0 -> HomeScreen(vm)
                            1 -> AgentsScreen(vm)
                            2 -> AskScreen(vm, onMic)
                            3 -> LedgerScreen(vm)
                            else -> SettingsScreen(vm)
                        }
                    }
                }
            }
        }
    }

    override fun onResume() {
        super.onResume()
        vm.refresh()
    }
}
